"""Correlate calls, bind sessions and reconcile their lifecycle."""

import time

from ...kernel.errors import PermissionDenied
from ...kernel.values import nonempty
from .assignments import handoff
from .context import has_children
from .coordination import check_session


def wait_bound(store, seconds):
    """Return one authenticated snapshot for the waiting, stopped or active task."""
    if not 0 <= seconds <= 3600:
        raise ValueError("binding timeout must be between 0 and 3600 seconds")
    deadline = time.monotonic() + seconds
    delay = 0.25
    while True:
        data = store.read()
        item = data["extensions"]["delegation"]["assignments"].get(store.actor)
        if not item or item["status"] != "prepared":
            return data
        if data["status"] != "active" or item["stage"] != data["current_stage"]:
            raise ValueError("assignment no longer active")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return data
        time.sleep(min(remaining, delay))
        delay = min(delay * 2, 1)


def launch(work, call):
    """Durably correlate one parent call with a prepared assignment before binding."""
    args = call.params
    key = args["assignment"]
    item = work.ext("delegation")["assignments"].get(key)
    if not item or item["parent"] != work.actor.id or item["instance_id"] != work.stage["instance_id"]:
        raise PermissionDenied("launch requires your direct child in the current instance")
    previous = item.get("launch")
    parent = work.assignment or work.ext("delegation")["main_history"][-1]
    thread = parent.get("thread_id") or parent.get("session_id")
    if not previous and (item["status"] != "prepared" or args["parent_thread"] != thread):
        raise PermissionDenied("launch requires a prepared assignment and matching parent thread")
    fields = ("parent_thread", "call_id", "name", "session_id", "thread_id")
    observed = {field: args[field] for field in fields if args[field] is not None}
    if previous:
        if any(previous[k] != observed[k] for k in previous.keys() & observed.keys()):
            raise ValueError("conflicting launch observation")
        observed = {**previous, **observed}
        if previous == observed:
            return work.response(launch=previous, reused=True)
    else:
        if observed.get("session_id") or observed.get("thread_id"):
            raise ValueError("missing original launch observation")
        for candidate in work.ext("delegation")["assignments"].values():
            launch_record = candidate.get("launch", {})
            if launch_record.get("parent_thread") == thread and launch_record.get("call_id") == args["call_id"]:
                raise ValueError("creation call already assigned")
    item["launch"] = observed
    work.changed("launch-observed", id=key)
    return work.response(launch=observed, reused=False)


def cleanup(work_item, call, request):
    args = call.params
    if call.action == "withdraw":
        if request.get("session_id") or args["session_id"] is not None:
            request["session_id"] = check_session(request, args["session_id"])
        request.update(host_cleanup="confirmed", host_cleanup_reason=nonempty(args["reason"]))
        work_item.changed("host-cleanup-confirmed", id=args["assignment"])
        return work_item.response(assignment=request)
    work_item.host.require("control")
    if args["action"] not in work_item.host.recovery_actions:
        raise ValueError("use a host recovery action for this closed assignment")
    if not request.get("session_id") and args["action"] != "list":
        raise ValueError("the host session is unknown. Inspect the host before confirming cleanup")
    return work_item.response(operation={
        "session_id": request.get("session_id"), "action": args["action"], "recovery": True,
        "message": args["message"], "timeout_ms": args["timeout_ms"],
    })


def control(work_item, args, request):
    status = request["status"]
    work_item.host.require("control")
    if status != "bound":
        raise ValueError("session must be bound")
    recovery = work_item.data["status"] != "active"
    if recovery and args["action"] not in work_item.host.recovery_actions:
        actions = sorted(work_item.host.recovery_actions)
        raise PermissionDenied(f"only recovery actions are available during shutdown: {actions}")
    return work_item.response(operation={
        "session_id": request["session_id"],
        "action": args["action"],
        "recovery": recovery,
        "message": args["message"],
        "timeout_ms": args["timeout_ms"],
    })


def bind(work_item, args, request, session_id):
    status = request["status"]
    launch_record = request.get("launch", {})
    if any(launch_record.get(key) and args[key] != launch_record[key] for key in ("session_id", "thread_id")):
        raise ValueError("binding disagrees with observed session")
    if status in ("bound", "returned") and request["thread_id"] == args["thread_id"]:
        return work_item.response(assignment=request, reused=True)
    sessions = [item for item in work_item.ext("delegation")["assignments"].values() if item["status"] == "bound"]
    if (
        status != "prepared"
        or any(a.get("session_id") == session_id for a in sessions)
        or any(h.get("session_id") == session_id for h in work_item.ext("delegation")["main_history"])
    ):
        raise ValueError("closed assignment or duplicate session")
    if args["thread_id"] and (
        any(a.get("thread_id") == args["thread_id"] for a in sessions)
        or any(h.get("thread_id") == args["thread_id"] for h in work_item.ext("delegation")["main_history"])
    ):
        raise ValueError("duplicate host thread")
    request.update(
        status="bound",
        session_id=session_id,
        thread_id=args["thread_id"],
        source=work_item.store.source,
        bound_revision=work_item.base_revision + 1,
    )
    work_item.changed("bound", id=args["assignment"], session_id=session_id, thread_id=args["thread_id"])
    return work_item.response(assignment=request)


def update(work_item, call):
    args = call.params
    request = work_item.ext("delegation")["assignments"].get(args["assignment"])
    if not request:
        raise ValueError("unknown assignment")
    if work_item.actor.id not in ("main", request["parent"]):
        raise PermissionDenied("assignment belongs to another member")
    status = request["status"]
    historical = request["instance_id"] != work_item.stage["instance_id"]
    if (
        request.get("host_cleanup") == "pending" and work_item.assignment is None
        and call.action in ("session", "withdraw")
    ):
        return cleanup(work_item, call, request)
    if historical:
        if status != "returned" or call.action not in ("bind", "handoff"):
            raise ValueError("assignment stage is sealed")
        if call.action == "bind" and request["thread_id"] != args["thread_id"]:
            raise ValueError("conflicting historical bind")
    if call.action == "session":
        return control(work_item, args, request)
    if call.action == "withdraw":
        if status not in ("prepared", "bound") or has_children(work_item, args["assignment"]):
            raise ValueError("closed assignment or outstanding children")
        if status == "bound":
            check_session(request, args["session_id"])
        request.update(status="withdrawn", reason=nonempty(args["reason"]), closed_revision=work_item.base_revision + 1)
        work_item.changed("withdrawn", id=args["assignment"])
        return work_item.response(assignment=request)
    session_id = check_session(request, args["session_id"])
    if call.action == "bind":
        return bind(work_item, args, request, session_id)
    return handoff(work_item, call, request, session_id)
