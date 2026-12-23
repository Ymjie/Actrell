"""Associate host events with the stored assignment, never with a caller-supplied role."""
from __future__ import annotations

import sys
from pathlib import Path
from uuid import uuid4

from .. import gateway
from ..coordination import check_session
from ..discovery import requirements
from ..operations import fingerprint
from ..project import ROOT
from .state import nonempty


def host_entry(host):
    if (ROOT / "bin/trellis").is_file():
        entry = [str(ROOT / "bin/trellis")]
    else:
        entry = [sys.executable, "-IBS", str(ROOT / "trellis")]
    return [*entry, "--host", host.name, "--project", str(host.project.root)]


def delegate(goal, args):
    if goal.directory is None:
        raise ValueError("delegation needs a persistent goal")
    data, model = goal.data, goal.architecture
    role = args.role
    model.role_file(role)
    identity = model.identity(role)
    if identity == "main":
        raise ValueError("cannot delegate the main identity")
    goal.authorize("delegate", identity=identity, role=role, output_dir=args.output_dir)
    inputs = {ref: goal.artifact(ref)["path"] for ref in args.input}
    output = goal.output_path(args.output_dir) if args.output_dir else None
    if output:
        ancestors = set()
        parent = goal.assignment
        while parent:
            ancestors.add(parent["assignment_id"])
            parent = data["assignments"].get(parent["parent"])
        for item in data["assignments"].values():
            if item["output_dir"] and item["assignment_id"] not in ancestors:
                other = Path(item["output_dir"])
                if output.is_relative_to(other) or other.is_relative_to(output):
                    raise ValueError("overlapping assignment workspaces")
    capabilities = list(dict.fromkeys(args.capability))
    for key in capabilities:
        if goal.assignment and key not in goal.assignment["capabilities"]:
            raise ValueError("cannot expand delegated capabilities")
        module, item = goal.catalog.capability(key)
        requirements(goal.host, item, model)
        module.command(item)
        module.contracts_for(item)
        goal.check_module(module, item, remember=True)
    if args.task:
        if goal.assignment and args.task != goal.assignment["task_id"]:
            raise ValueError("cannot expand delegated task scope")
        module, task = gateway.resolve(args.task, goal.host.project, model)
        module.task(task)
        goal.check_module(module, remember=True)
    excluded = {nonempty(value) for value in args.exclude_session}
    excluded.update(a["session_id"] for a in data["assignments"].values() if "session_id" in a)
    constraints = data["constraints"] + args.constraint
    if goal.assignment:
        excluded.update(goal.assignment["exclude_sessions"])
        constraints.extend(goal.assignment["constraints"])
    record = {
        "assignment_id": uuid4().hex, "goal_id": data["goal_id"], "instance_id": data["architecture"]["instance_id"],
        "architecture": model.name, "host": goal.host.name, "task_id": args.task, "capabilities": capabilities,
        "parent": goal.actor["id"], "identity": identity, "role": role, "responsibility": nonempty(args.responsibility),
        "question": nonempty(args.question), "inputs": inputs, "constraints": list(dict.fromkeys(constraints)),
        "output_dir": str(output) if output else None, "acceptance": data["acceptance"], "status": "prepared",
        "exclude_sessions": sorted(excluded), "revision": data["revision"] + 1,
    }
    record["coordination"] = model.driver.prepare(record.copy())
    call = goal.host.spawn({**record, "entry": host_entry(goal.host)})
    data["assignments"][record["assignment_id"]] = record
    goal.changed("prepared", id=record["assignment_id"])
    return goal.response(assignment=record, call=call)


def lookup(goal, assignment_id):
    request = goal.data["assignments"].get(assignment_id)
    if not request or request["instance_id"] != goal.data["architecture"]["instance_id"]:
        raise ValueError("unknown assignment in this architecture instance")
    if goal.actor["id"] not in ("main", request["parent"]):
        raise ValueError("assignment belongs to another member")
    return request


def observe(goal, args):
    request = lookup(goal, args.assignment)
    status = request["status"]
    if args.command == "session":
        goal.authorize("control", assignment=request, action_name=args.action)
        if status != "bound":
            raise ValueError("session must be bound")
        if goal.data["status"] != "active" and args.action not in ("list", "wait", "interrupt"):
            raise ValueError("only inspect or stop a session during shutdown")
        call = goal.host.session(request["session_id"], args.action, message=args.message, timeout_ms=args.timeout_ms)
        return goal.response(call=call)
    if args.command == "withdraw":
        goal.authorize("control", assignment=request)
        if status not in ("prepared", "bound"):
            raise ValueError("assignment already closed")
        if status == "bound":
            check_session(request, args.session_id)
        if any(op["status"] == "pending" and op["binding"]["actor"] == args.assignment
               for op in goal.data["operations"].values()):
            raise ValueError("reconcile member operations before withdrawing")
        request.update(status="withdrawn", reason=nonempty(args.reason))
        goal.changed("withdrawn", id=args.assignment)
        return goal.response(assignment=request)
    session_id = check_session(request, args.session_id)
    if args.command == "bind":
        goal.authorize("bind", assignment=request)
        if status == "bound":
            return goal.response(assignment=request, reused=True)
        if status != "prepared" or any(a.get("session_id") == session_id for a in goal.data["assignments"].values()):
            raise ValueError("closed assignment or duplicate session")
        request.update(status="bound", session_id=session_id)
        goal.changed("bound", id=args.assignment)
        return goal.response(assignment=request)
    if status not in ("bound", "returned"):
        raise ValueError("bind the actual session before handoff")
    artifacts = {}
    for name in args.artifact:
        if not request["output_dir"]:
            raise ValueError("read-only assignment")
        root = Path(request["output_dir"])
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError("out-of-scope handoff")
        artifacts[str(path)] = fingerprint(path)
    reply = {"session_id": session_id, "summary": nonempty(args.summary), "verdict": args.verdict,
             "artifacts": artifacts, "assignment_id": args.assignment}
    if status == "returned":
        if reply != request["reply"]:
            raise ValueError("conflicting handoff")
        return goal.response(reply=reply, stale=goal.stale(request["inputs"]), reused=True)
    goal.authorize("receive", assignment=request, reply=reply)
    if any(op["status"] == "pending" and op["binding"]["actor"] == args.assignment
           for op in goal.data["operations"].values()):
        raise ValueError("member still has pending operations")
    goal.architecture.driver.validate(request, reply)
    request.update(status="returned", reply=reply)
    goal.changed("returned", id=args.assignment)
    return goal.response(reply=reply, stale=goal.stale(request["inputs"]), reused=False)
