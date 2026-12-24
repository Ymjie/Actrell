"""Bind portable assignments to actual host sessions and accepted output versions."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from uuid import uuid4

from ..kernel.errors import InvalidRequest, PermissionDenied
from .access import authorize, has_children
from .architectures import CloseAssignment, GrantInputs
from .artifacts import artifact_name, overlaps
from .coordination import check_session
from .facts import accepted_refs, assignment_progress, receipt_inputs
from ..kernel.values import distinct, nonempty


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


def normalize_outputs(items):
    outputs = []
    names = set()
    paths = []
    for index, item in enumerate(items):
        field = f"outputs[{index}]"
        try:
            name = artifact_name(item["name"].strip())
        except ValueError as error:
            raise InvalidRequest(str(error), field=field + ".name") from error
        if name.casefold() in names:
            raise InvalidRequest("duplicate output name", field=field + ".name")
        path = Path(item["path"].strip())
        if path.is_absolute() or ".." in path.parts or not path.parts or "\0" in str(path):
            raise InvalidRequest("expected relative output path", field=field + ".path")
        if any(overlaps(old, path) for old in paths):
            raise InvalidRequest("duplicate output path", field=field + ".path")
        names.add(name.casefold())
        paths.append(path)
        outputs.append({"name": name, "path": str(path), "format": item["format"].strip()})
    return outputs


def delegate(work_item, args):
    data, model = work_item.data, work_item.model
    identity = model.identity(args["role"])
    if identity == "main":
        raise PermissionDenied("cannot delegate the main identity")
    inputs = {ref: work_item.artifacts.require(ref)["path"] for ref in args["input"]}
    output = work_item.artifacts.output_path(args["output_dir"], directory=True) if args["output_dir"] else None
    if output:
        ancestors = set()
        parent = work_item.assignment
        while parent:
            ancestors.add(parent["assignment_id"])
            parent = data["extensions"]["delegation"]["assignments"].get(parent["parent"])
        for other in data["extensions"]["delegation"]["assignments"].values():
            if (
                other["output_dir"]
                and other["assignment_id"] not in ancestors
                and overlaps(output, Path(other["output_dir"]))
            ):
                raise ValueError("overlapping assignment output directories")
    for ref in args["supersede"]:
        item = data["extensions"]["provenance"]["artifacts"].get(ref)
        if (not output or not item or item["original"] or not work_item.artifacts.in_stage(item)
                or data["extensions"]["provenance"]["latest"][item["name"]] != ref):
            raise PermissionDenied(f"cannot supersede {ref} from this assignment")
        if item["actor"] == "main" and not work_item.assignment:
            continue
        old = data["extensions"]["delegation"]["assignments"].get(item["actor"])
        if (
            not old
            or old["status"] not in ("returned", "withdrawn")
            or work_item.actor["id"] not in ("main", old["parent"])
        ):
            raise PermissionDenied(f"cannot supersede {ref} from this assignment")
    excluded = {nonempty(value) for value in args["exclude_session"]}
    excluded.update(h["session_id"] for h in data["extensions"]["delegation"]["main_history"] if h.get("session_id"))
    constraints = work_item.assignment["constraints"] if work_item.assignment else data["extensions"]["delegation"]["constraints"]
    if work_item.assignment:
        excluded.update(work_item.assignment["exclude_sessions"])
    for index, item in enumerate(args["outputs"]):
        try:
            resolved = (output / item["path"]).resolve()
        except (OSError, RuntimeError) as error:
            raise InvalidRequest(str(error), field=f"outputs[{index}].path") from error
        if resolved == output or not resolved.is_relative_to(output):
            raise InvalidRequest("outside output directory", field=f"outputs[{index}].path")
    key = uuid4().hex
    member_key = work_item.store.entry_key(key)
    record = {
        "assignment_id": key,
        "task_key": args["task_key"],
        "outputs": args["outputs"],
        "work_id": data["id"],
        "instance_id": work_item.stage["instance_id"],
        "stage": work_item.stage["id"],
        "parent": work_item.actor["id"],
        "member_key_digest": hashlib.sha256(member_key.encode()).hexdigest(),
        "identity": identity,
        "role": args["role"],
        "responsibility": nonempty(args["responsibility"]),
        "question": nonempty(args["question"]),
        "inputs": inputs,
        "constraints": distinct([*constraints, *args["constraint"]]),
        "supersede": distinct(args["supersede"]),
        "output_dir": str(output) if output else None,
        "status": "prepared",
        "exclude_sessions": sorted(excluded),
        "revision": work_item.base_revision + 1,
    }
    data["extensions"]["delegation"]["assignments"][key] = record
    work_item.changed("prepared", id=key, inputs=list(inputs), task_key=args["task_key"])
    return work_item.response(assignment=record)


def launch(work, args):
    """Durably correlate one parent call with a prepared assignment before binding."""
    key = args["assignment"]
    item = work.ext("delegation")["assignments"].get(key)
    if not item or item["parent"] != work.actor["id"] or item["instance_id"] != work.stage["instance_id"]:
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
            call = candidate.get("launch", {})
            if call.get("parent_thread") == thread and call.get("call_id") == args["call_id"]:
                raise ValueError("creation call already assigned")
    item["launch"] = observed
    work.changed("launch-observed", id=key)
    return work.response(launch=observed, reused=False)


def update(work_item, args):
    request = work_item.ext("delegation")["assignments"].get(args["assignment"])
    if not request:
        raise ValueError("unknown assignment")
    if work_item.actor["id"] not in ("main", request["parent"]):
        raise PermissionDenied("assignment belongs to another member")
    status = request["status"]
    historical = request["instance_id"] != work_item.stage["instance_id"]
    if (
        request.get("host_cleanup") == "pending" and work_item.assignment is None
        and args["command"] in ("session", "withdraw")
    ):
        if args["command"] == "withdraw":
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
    if historical:
        if status != "returned" or args["command"] not in ("bind", "handoff"):
            raise ValueError("assignment stage is sealed")
        if args["command"] == "bind" and request["thread_id"] != args["thread_id"]:
            raise ValueError("conflicting historical bind")
    if args["command"] == "session":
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
    if args["command"] == "withdraw":
        if status not in ("prepared", "bound") or has_children(work_item, args["assignment"]):
            raise ValueError("closed assignment or outstanding children")
        if status == "bound":
            check_session(request, args["session_id"])
        request.update(status="withdrawn", reason=nonempty(args["reason"]), closed_revision=work_item.base_revision + 1)
        work_item.changed("withdrawn", id=args["assignment"])
        return work_item.response(assignment=request)
    session_id = check_session(request, args["session_id"])
    if args["command"] == "bind":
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
    return handoff(work_item, args, request, session_id)


def handoff(work_item, args, request, session_id):
    if request["status"] not in ("bound", "returned") or has_children(work_item, args["assignment"]):
        raise ValueError("bind the session and close child assignments before handoff")
    if work_item.actor["id"] != request["parent"]:
        raise PermissionDenied("handoff requires the direct parent")
    if len(args["ref"]) != len(set(args["ref"])):
        raise ValueError("duplicate handoff reference")
    artifacts = {}
    for ref in args["ref"]:
        item = work_item.artifacts.items.get(ref)
        if (
            not item
            or item["actor"] != args["assignment"]
            or not request["output_dir"]
            or item["instance_id"] != request["instance_id"]
            or not Path(item["path"]).is_relative_to(request["output_dir"])
        ):
            raise PermissionDenied(f"expected a version produced by this assignment: {ref}")
        artifacts[ref] = item["digest"]
    original = None
    if "replies" in work_item.uses:
        from .replies import for_handoff

        original = for_handoff(work_item, args, request, session_id)
    summary = args["summary"]
    if summary is None and original:
        summary = original["message"]
    reply = {
        "session_id": session_id,
        "summary": nonempty(summary),
        "task_key": request["task_key"],
        "verdict": args["verdict"],
        "artifacts": artifacts,
        "assignment_id": args["assignment"],
    }
    if original:
        reply["reply_id"] = original["reply_id"]
    inputs = original["inputs"] if original else work_item.artifacts.active_inputs(request)
    stale = work_item.artifacts.stale(args["ref"] or inputs)
    if request["status"] == "returned":
        if reply != request["reply"]:
            raise ValueError("conflicting handoff")
        return work_item.response(reply=reply, stage=request["stage"], stale=stale, reused=True)
    if stale and args["verdict"] == "accepted":
        raise ValueError("stale inputs or outputs, use partial or withdraw")
    request.update(status="returned", reply=reply, returned_revision=work_item.base_revision + 1)
    if args["verdict"] == "accepted" and work_item.artifacts.stale(args["ref"]):
        raise ValueError("include the parent drafts used by child outputs in the accepted handoff")
    work_item.changed("returned", id=args["assignment"], reply_id=reply.get("reply_id"), verdict=args["verdict"], refs=args["ref"])
    return work_item.response(reply=reply, stale=stale, reused=False)


def team(work_item, stage=None, *, detail=False):
    table = work_item.ext("delegation")["assignments"]
    nodes = []
    review = set()
    for item in table.values():
        if stage and item["stage"] != stage:
            continue
        if work_item.assignment:
            current = item
            while current and current["assignment_id"] != work_item.actor["id"]:
                current = table.get(current["parent"])
            if not current:
                continue
        node = {
            name: item.get(name)
            for name in (
                "assignment_id",
                "task_key",
                "outputs",
                "parent",
                "role",
                "stage",
                "responsibility",
                "status",
                "session_id",
                "thread_id",
                "source",
                "launch",
                "reason",
                "closed_revision",
                "host_cleanup",
            )
        }
        reply = item.get("reply", {})
        outputs = reply.get("artifacts", {})
        node.update(
            verdict=reply.get("verdict"),
            accepted_refs=[],
            stale=work_item.artifacts.stale(outputs or receipt_inputs(work_item, item))
            if "provenance" in work_item.uses else None,
            verification=item.get("verification", "unconfirmed"),
        )
        if not work_item.assignment or item["parent"] == work_item.actor["id"]:
            review.add(item["assignment_id"])
            if detail and reply:
                node["handoff"] = reply
        elif reply:
            node["accepted_refs"] = list(accepted_refs(work_item, item["assignment_id"]))
        nodes.append(node)
    progress = assignment_progress(work_item, review)
    for node in nodes:
        node.update(progress.get(node["assignment_id"], {}))
    result = work_item.response(team=nodes)
    if detail:
        result["replies"] = {
            key: reply for key, reply in work_item.ext("delegation")["replies"].items()
            if reply["assignment_id"] in review
        }
    return result


def apply_operations(work, operations, *, delivery=False):
    """Only the initiating request runs policy. Operations cannot dispatch more operations."""
    for operation in operations:
        if not isinstance(operation, (GrantInputs, CloseAssignment)):
            raise ValueError("unknown architecture operation")
        key = nonempty(operation.assignment_id)
        record = work.ext("delegation")["assignments"].get(key)
        if not record or record["instance_id"] != work.stage["instance_id"]:
            raise ValueError("operation requires an assignment in the current instance")
        parent = record["parent"] == work.actor["id"]
        if isinstance(operation, GrantInputs):
            authorize(work, "grant-inputs")
            if not parent or record["status"] != "bound":
                raise PermissionDenied("grant requires your bound direct child")
            if not isinstance(operation.refs, (tuple, list)) or not operation.refs:
                raise ValueError("grant requires versions")
            granted = []
            replaced = []
            for value in operation.refs:
                ref = nonempty(value)
                artifact = work.artifacts.require(ref)
                if ref not in record["inputs"]:
                    for old in list(record["inputs"]):
                        if work.artifacts.items[old]["name"] == artifact["name"]:
                            del record["inputs"][old]
                            replaced.append(old)
                    record["inputs"][ref] = artifact["path"]
                    granted.append(ref)
            if granted:
                work.changed("inputs-granted", id=key, refs=granted, replaced=replaced)
        else:
            authorize(work, "close-assignment")
            if delivery:
                raise ValueError("delivery cannot close assignments")
            if not parent and work.assignment:
                raise PermissionDenied("cannot close another member's assignment")
            if record["status"] not in ("prepared", "bound") or has_children(work, key):
                raise ValueError("closed assignment or outstanding children")
            reason = nonempty(operation.reason)
            record.update(status="withdrawn", reason=reason, closed_revision=work.base_revision + 1,
                          host_cleanup="pending")
            work.closed[key] = reason
            work.changed("closed", id=key, reason=reason)
