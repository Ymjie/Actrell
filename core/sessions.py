"""Bind portable assignments to actual host sessions and accepted output versions."""

from __future__ import annotations

import hashlib
import time
from copy import deepcopy
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

from .artifacts import overlaps
from .coordination import check_session
from .policy import assignment_view, reply_view
from .state import distinct, nonempty


def wait_bound(store, seconds):
    if not 0 <= seconds <= 3600:
        raise ValueError("--wait-bound must be between 0 and 3600 seconds")
    deadline = time.monotonic() + seconds
    delay = 0.25
    while True:
        data = store.read()
        item = data["assignments"].get(store.actor)
        if item and item.get("closed_revision"):
            return {
                "work_id": store.work_id, "revision": data["revision"], "status": "withdrawn",
                "reason": item["reason"], "closed_revision": item["closed_revision"],
                "stage": item["stage"], "host_cleanup": item.get("host_cleanup"),
            }
        if not item or item["status"] != "prepared":
            return None
        if data["status"] != "active" or item["stage"] != data["current_stage"]:
            raise ValueError("assignment no longer active")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {
                "work_id": store.work_id,
                "revision": data["revision"],
                "pending": "bind",
                "retry": "context --wait-bound 15",
            }
        time.sleep(min(remaining, delay))
        delay = min(delay * 2, 1)


def delegate(work_item, args):
    data, model = work_item.data, work_item.architecture
    identity = model.identity(args.role)
    if identity == "main":
        raise ValueError("cannot delegate the main identity")
    work_item.authorize("delegate", identity=identity, role=args.role, writable=bool(args.output_dir))
    inputs = {ref: work_item.artifacts.require(ref)["path"] for ref in args.input}
    output = work_item.artifacts.output_path(args.output_dir, directory=True) if args.output_dir else None
    if output:
        ancestors = set()
        parent = work_item.assignment
        while parent:
            ancestors.add(parent["assignment_id"])
            parent = data["assignments"].get(parent["parent"])
        for other in data["assignments"].values():
            if (
                other["output_dir"]
                and other["assignment_id"] not in ancestors
                and overlaps(output, Path(other["output_dir"]))
            ):
                raise ValueError("overlapping assignment output directories")
    for ref in args.supersede:
        item = data["artifacts"].get(ref)
        if not output or not item or item["original"] or data["latest"][item["name"]] != ref:
            raise ValueError(f"cannot supersede {ref} from this assignment")
        if item["actor"] == "main" and not work_item.assignment and work_item.artifacts.in_stage(item):
            continue
        old = data["assignments"].get(item["actor"])
        if (
            not old
            or old["status"] not in ("returned", "withdrawn")
            or work_item.actor["id"] not in ("main", old["parent"])
        ):
            raise ValueError(f"cannot supersede {ref} from this assignment")
    excluded = {nonempty(value) for value in args.exclude_session}
    excluded.update(h["session_id"] for h in data["main_history"] if h.get("session_id"))
    constraints = work_item.assignment["constraints"] if work_item.assignment else data["constraints"]
    if work_item.assignment:
        excluded.update(work_item.assignment["exclude_sessions"])
    member_key = token_urlsafe(32)
    record = {
        "assignment_id": uuid4().hex,
        "work_id": data["work_id"],
        "instance_id": work_item.stage["instance_id"],
        "stage": work_item.stage["id"],
        "parent": work_item.actor["id"],
        "member_key_digest": hashlib.sha256(member_key.encode()).hexdigest(),
        "identity": identity,
        "role": args.role,
        "responsibility": nonempty(args.responsibility),
        "question": nonempty(args.question),
        "inputs": inputs,
        "constraints": distinct([*constraints, *args.constraint]),
        "supersede": distinct(args.supersede),
        "output_dir": str(output) if output else None,
        "status": "prepared",
        "exclude_sessions": sorted(excluded),
        "revision": data["revision"] + 1,
    }
    driver = work_item.policy_driver()
    record["coordination"] = deepcopy(driver.prepare(assignment_view(record)))
    data["assignments"][record["assignment_id"]] = record
    work_item.changed("prepared", id=record["assignment_id"])
    return work_item.response(assignment=record, member_key=member_key)


def has_children(work_item, key):
    return any(
        a["parent"] == key and a["status"] in ("prepared", "bound") for a in work_item.data["assignments"].values()
    )


def observe(work_item, args):
    request = work_item.data["assignments"].get(args.assignment)
    if not request:
        raise ValueError("unknown assignment")
    if work_item.actor["id"] not in ("main", request["parent"]):
        raise ValueError("assignment belongs to another member")
    status = request["status"]
    historical = request["instance_id"] != work_item.stage["instance_id"]
    if (
        request.get("host_cleanup") == "pending" and work_item.assignment is None
        and args.command in ("session", "withdraw")
    ):
        current = work_item.stage
        if historical:
            work_item.attach(work_item.data["stages"][request["stage"]])
        try:
            work_item.check_permission("control", recovery=True)
        finally:
            if historical:
                work_item.attach(current)
        if args.command == "withdraw":
            if request.get("session_id") or args.session_id is not None:
                request["session_id"] = check_session(request, args.session_id)
            request.update(host_cleanup="confirmed", host_cleanup_reason=nonempty(args.reason))
            work_item.changed("host-cleanup-confirmed", id=args.assignment)
            return work_item.response(assignment=request)
        work_item.host.require("control")
        if args.action not in work_item.host.recovery_actions:
            raise ValueError("use a host recovery action for this closed assignment")
        if not request.get("session_id") and args.action != "list":
            raise ValueError("the host session is unknown. Inspect the host before confirming cleanup")
        return work_item.response(operation={
            "session_id": request.get("session_id"), "action": args.action, "recovery": True,
            "message": args.message, "timeout_ms": args.timeout_ms,
        })
    if historical:
        if status != "returned" or args.command not in ("bind", "handoff"):
            raise ValueError("assignment stage is sealed")
        if args.command == "bind" and request["thread_id"] != args.thread_id:
            raise ValueError("conflicting historical bind")
    if args.command == "session":
        work_item.authorize("control", assignment_id=args.assignment, action_name=args.action)
        work_item.host.require("control")
        if status != "bound":
            raise ValueError("session must be bound")
        recovery = work_item.data["status"] != "active"
        if recovery and args.action not in work_item.host.recovery_actions:
            actions = sorted(work_item.host.recovery_actions)
            raise ValueError(f"only recovery actions are available during shutdown: {actions}")
        return work_item.response(operation={
            "session_id": request["session_id"],
            "action": args.action,
            "recovery": recovery,
            "message": args.message,
            "timeout_ms": args.timeout_ms,
        })
    if args.command == "withdraw":
        work_item.authorize("control", assignment_id=args.assignment)
        if status not in ("prepared", "bound") or has_children(work_item, args.assignment):
            raise ValueError("closed assignment or outstanding children")
        if status == "bound":
            check_session(request, args.session_id)
        request.update(status="withdrawn", reason=nonempty(args.reason))
        work_item.changed("withdrawn", id=args.assignment)
        return work_item.response(assignment=request)
    session_id = check_session(request, args.session_id)
    if args.command == "bind":
        if status in ("bound", "returned") and request["thread_id"] == args.thread_id:
            return work_item.response(assignment=request, reused=True)
        work_item.check_revision()
        work_item.authorize("bind", assignment_id=args.assignment, session_id=session_id, thread_id=args.thread_id)
        sessions = [item for item in work_item.data["assignments"].values() if item["status"] == "bound"]
        if (
            status != "prepared"
            or any(a.get("session_id") == session_id for a in sessions)
            or any(h.get("session_id") == session_id for h in work_item.data["main_history"])
        ):
            raise ValueError("closed assignment or duplicate session")
        if args.thread_id and (
            any(a.get("thread_id") == args.thread_id for a in sessions)
            or any(h.get("thread_id") == args.thread_id for h in work_item.data["main_history"])
        ):
            raise ValueError("duplicate host thread")
        request.update(
            status="bound",
            session_id=session_id,
            thread_id=args.thread_id,
            source="caller_reported",
            bound_revision=work_item.base_revision + 1,
        )
        work_item.changed("bound", id=args.assignment)
        return work_item.response(assignment=request)
    return handoff(work_item, args, request, session_id)


def handoff(work_item, args, request, session_id):
    if request["status"] not in ("bound", "returned") or has_children(work_item, args.assignment):
        raise ValueError("bind the session and close child assignments before handoff")
    if work_item.actor["id"] != request["parent"]:
        raise ValueError("handoff requires the direct parent")
    if len(args.ref) != len(set(args.ref)):
        raise ValueError("duplicate handoff reference")
    artifacts = {}
    for ref in args.ref:
        item = work_item.artifacts.items.get(ref)
        if (
            not item
            or item["actor"] != args.assignment
            or not request["output_dir"]
            or item["instance_id"] != request["instance_id"]
            or not Path(item["path"]).is_relative_to(request["output_dir"])
        ):
            raise ValueError(f"expected a version produced by this assignment: {ref}")
        artifacts[ref] = item["digest"]
    reply = {
        "session_id": session_id,
        "summary": nonempty(args.summary),
        "verdict": args.verdict,
        "artifacts": artifacts,
        "assignment_id": args.assignment,
    }
    # Unstructured replies depend on all assigned inputs. File receipts have explicit dependencies.
    stale = work_item.artifacts.stale(args.ref or work_item.artifacts.active_inputs(request))
    if request["status"] == "returned":
        if reply != request["reply"]:
            raise ValueError("conflicting handoff")
        return work_item.response(reply=reply, stage=request["stage"], stale=stale, reused=True)
    work_item.check_revision()
    proposed = reply_view(reply)
    work_item.authorize("receive", assignment_id=args.assignment, reply=proposed)
    if stale and args.verdict == "accepted":
        raise ValueError("stale inputs or outputs, use partial or withdraw")
    work_item.policy_driver().validate(assignment_view(request), proposed)
    request.update(status="returned", reply=reply, returned_revision=work_item.base_revision + 1)
    if args.verdict == "accepted" and work_item.artifacts.stale(args.ref):
        raise ValueError("include the parent drafts used by child outputs in the accepted handoff")
    work_item.changed("returned", id=args.assignment)
    return work_item.response(reply=reply, stale=stale, reused=False)


def team(work_item, stage=None):
    table = work_item.data["assignments"]
    nodes = []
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
                "parent",
                "role",
                "stage",
                "responsibility",
                "status",
                "session_id",
                "thread_id",
                "source",
                "reason",
                "closed_revision",
                "host_cleanup",
            )
        }
        reply = item.get("reply", {})
        outputs = reply.get("artifacts", {})
        node.update(
            verdict=reply.get("verdict"),
            accepted_refs=list(outputs) if reply.get("verdict") == "accepted" else [],
            stale=work_item.artifacts.stale(outputs or work_item.artifacts.active_inputs(item)),
            verification=item.get("verification", "unconfirmed"),
        )
        nodes.append(node)
    return work_item.response(team=nodes)
