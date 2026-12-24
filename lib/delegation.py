"""Validate assignment inputs, output boundaries and member handoffs."""

import hashlib
from pathlib import Path
from uuid import uuid4

from ..kernel.errors import InvalidRequest, PermissionDenied
from ..kernel.values import distinct, nonempty
from .artifacts import artifact_name, overlaps
from .context import has_children
from .replies import for_handoff
from .verdict import record_verdict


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


def check_directory(work_item, output):
    assignments = work_item.data["assignments"]
    ancestors = set()
    parent = work_item.assignment
    while parent:
        ancestors.add(parent["assignment_id"])
        parent = assignments.get(parent["parent"])
    for other in assignments.values():
        if (
            other["output_dir"]
            and other["assignment_id"] not in ancestors
            and overlaps(output, Path(other["output_dir"]))
        ):
            raise ValueError("overlapping assignment output directories")


def check_replacements(work_item, output, refs):
    for ref in refs:
        item = work_item.artifacts.items.get(ref)
        if (not output or not item or item["original"] or not work_item.artifacts.in_stage(item)
                or work_item.artifacts.latest[item["name"]] != ref):
            raise PermissionDenied(f"cannot supersede {ref} from this assignment")
        if item["actor"] == "main" and not work_item.assignment:
            continue
        old = work_item.data["assignments"].get(item["actor"])
        if (
            not old
            or old["status"] not in ("returned", "withdrawn")
            or work_item.actor.id not in ("main", old["parent"])
        ):
            raise PermissionDenied(f"cannot supersede {ref} from this assignment")


def check_outputs(output, items):
    for index, item in enumerate(items):
        try:
            resolved = (output / item["path"]).resolve()
        except (OSError, RuntimeError) as error:
            raise InvalidRequest(str(error), field=f"outputs[{index}].path") from error
        if resolved == output or not resolved.is_relative_to(output):
            raise InvalidRequest("outside output directory", field=f"outputs[{index}].path")


def excluded_sessions(work, sessions):
    excluded = {nonempty(value) for value in sessions}
    excluded.update(h["session_id"] for h in work.data["main_history"] if h.get("session_id"))
    if work.assignment:
        excluded.update(work.assignment["exclude_sessions"])
    return sorted(excluded)


def role_identity(work, role):
    if role not in work.model.roles:
        raise PermissionDenied(f"{work.model.name}: unknown role: {role}")
    return work.model.identities.get(role, role)


def delegate(work_item, call):
    args = call.params
    identity = role_identity(work_item, args["role"])
    if identity == "main":
        raise PermissionDenied("cannot delegate the main identity")
    inputs = {ref: work_item.artifacts.require(ref)["path"] for ref in args["input"]}
    output = work_item.artifacts.output_path(args["output_dir"], directory=True) if args["output_dir"] else None
    if output:
        check_directory(work_item, output)
    check_replacements(work_item, output, args["supersede"])
    check_outputs(output, args["outputs"])
    constraints = work_item.assignment["constraints"] if work_item.assignment else work_item.data["constraints"]
    key = uuid4().hex
    member_key = work_item.store.entry_key(key)
    record = {
        "assignment_id": key, "task_key": args["task_key"],
        "outputs": args["outputs"],
        "work_id": work_item.data["id"],
        "instance_id": work_item.stage["instance_id"], "stage": work_item.stage["id"],
        "parent": work_item.actor.id,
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
        "exclude_sessions": excluded_sessions(work_item, args["exclude_session"]),
        "revision": work_item.base_revision + 1,
    }
    work_item.data["assignments"][key] = record
    work_item.changed("prepared", id=key, inputs=list(inputs), task_key=args["task_key"])
    return work_item.response(assignment=record)


def selected_artifacts(work_item, args, request):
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
    return artifacts


def handoff(work_item, call, request, session_id):
    args = call.params
    if request["status"] not in ("bound", "returned") or has_children(work_item, args["assignment"]):
        raise ValueError("bind the session and close child assignments before handoff")
    if work_item.actor.id != request["parent"]:
        raise PermissionDenied("handoff requires the direct parent")
    artifacts = selected_artifacts(work_item, args, request)
    original = for_handoff(work_item, call, request, session_id)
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
    record_verdict(work_item, request, reply, stale)
    work_item.changed("returned", id=args["assignment"], reply_id=reply.get("reply_id"), verdict=args["verdict"], refs=args["ref"])
    return work_item.response(reply=reply, stale=stale, reused=False)


def grant_inputs(work, key, refs):
    record = work.data["assignments"].get(key)
    if (not record or record["instance_id"] != work.stage["instance_id"] or record["status"] != "bound"
            or record["parent"] != work.actor.id):
        raise PermissionDenied("grant requires your bound direct child")
    work.host.require("delegation")
    granted = []
    replaced = []
    for ref in refs:
        artifact = work.artifacts.require(ref)
        if ref in record["inputs"]:
            continue
        for old in list(record["inputs"]):
            if work.artifacts.items[old]["name"] == artifact["name"]:
                del record["inputs"][old]
                replaced.append(old)
        record["inputs"][ref] = artifact["path"]
        granted.append(ref)
    if granted:
        work.changed("inputs-granted", id=key, refs=granted, replaced=replaced)
    return {"id": key, "refs": granted, "replaced": replaced, "revision": work.base_revision + 1}
