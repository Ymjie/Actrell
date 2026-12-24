"""Validate a homogeneous set of registrations against one mutable transaction."""

from pathlib import Path
from uuid import uuid4

from . import facts
from ..kernel.declarations import names
from ..kernel.errors import InvalidRequest, InvalidState, KernelError, PermissionDenied, RequestConflict
from ..kernel.values import nonempty


def normalize(work_item, command, row):
    if command == "evidence":
        receipt = row.get("receipt")
        return {
            "criterion": nonempty(row["criterion"]) if row.get("criterion") is not None else None,
            "basis": nonempty(row.get("basis")),
            "refs": names(row.get("refs", []), "refs"),
            "receipt": nonempty(receipt) if receipt is not None else None,
        }
    original = command == "add-input"
    path = nonempty(row.get("path"))
    if original:
        path = str(Path(path).expanduser().resolve())
    else:
        root, resolved = work_item.artifacts.output_location(path)
        path = str(resolved.relative_to(root))
    return {
        "name": nonempty(row.get("name")),
        "fmt": nonempty(row.get("format")),
        "raw": path,
        "sources": names(row.get("sources", []), "sources"),
        "original": original,
    }


def evidence(work_item, row):
    if row["criterion"] is None:
        if work_item.criteria or not row["refs"]:
            raise ValueError("supply an effective criterion or bind a version when there are no criteria")
    elif row["criterion"] not in work_item.criteria:
        raise ValueError("unknown acceptance criterion")
    if row["receipt"] and work_item.assignment:
        receipt = work_item.ext("delegation")["assignments"].get(row["receipt"])
        if not receipt or receipt["parent"] != work_item.actor["id"]:
            raise PermissionDenied("receipt outside assignment")
    if work_item.assignment:
        for ref in row["refs"]:
            work_item.artifacts.require(ref)
    if issue := facts.evidence_issue(work_item, row):
        raise ValueError(issue)
    refs = facts.evidence_refs(work_item, row)
    item = {
        **row,
        "digests": {key: work_item.artifacts.require(key)["digest"] for key in refs},
        "actor": work_item.actor["id"],
        "stage": work_item.stage["id"],
    }
    for existing in work_item.ext("evidence")["evidence"]:
        if all(existing[k] == value for k, value in item.items()):
            return existing
    item["revision"] = work_item.base_revision + 1
    item["evidence_id"] = "ev-" + uuid4().hex
    work_item.ext("evidence")["evidence"].append(item)
    return item


def normalize_rows(work_item, action, raw_rows):
    rows = []
    for index, raw in enumerate(raw_rows):
        try:
            rows.append(normalize(work_item, action, raw))
        except KernelError as error:
            error.index = index
            raise
        except (OSError, RuntimeError, ValueError) as error:
            raise InvalidRequest(str(error), action=action, index=index, field="path") from error
    return rows


def replay_valid(work_item, action, result, request_id):
    items = result.get("results") or [result["evidence" if action == "evidence" else "artifact"]]
    if action == "evidence":
        return all(not facts.evidence_issue(work_item, item) for item in items)
    for item in items:
        try:
            digest = work_item.artifacts.files.digest(Path(item["path"]))
        except (ValueError, OSError) as error:
            raise RequestConflict(request_id, "file", action=action) from error
        if digest != item["digest"]:
            raise RequestConflict(request_id, "file", action=action)
    return not work_item.artifacts.stale([item["ref"] for item in items])


def register(work_item, args):
    action, rows = args["command"], args["rows"]
    result = []
    used = set()
    for index, row in enumerate(rows):
        try:
            if action == "evidence":
                before = len(work_item.ext("evidence")["evidence"])
                item = evidence(work_item, row)
                if len(work_item.ext("evidence")["evidence"]) != before:
                    work_item.changed(action, evidence_id=item["evidence_id"], refs=facts.evidence_refs(work_item, item))
            else:
                if row["name"] in used:
                    raise InvalidRequest("duplicate name", action=action, index=index, field="name")
                used.add(row["name"])
                item = work_item.artifacts.register(**row)
                if item["revision"] == work_item.base_revision + 1:
                    work_item.changed(action, ref=item["ref"], previous=item["previous"], sources=item["sources"])
            result.append(item)
        except KernelError as error:
            error.index = index
            raise
        except (OSError, ValueError) as error:
            raise InvalidState(str(error), action=action, index=index) from error
    if action != "evidence":
        for index, item in enumerate(result):
            if work_item.artifacts.stale([item["ref"]]):
                raise InvalidState(f"sources now stale for {item['ref']}", action=action, index=index, ref=item["ref"])
    return work_item.response(**response_items(work_item, args, result), reused=False)


def response_items(work_item, args, result):
    if work_item.assignment and args["command"] == "publish":
        artifacts = work_item.artifacts
        result = [
            {
                **item,
                "sources": [key for key in item["sources"] if artifacts.visible(artifacts.items[key])],
            }
            for item in result
        ]
    if args["batch"]:
        return {"results": result}
    key = "evidence" if args["command"] == "evidence" else "artifact"
    return {key: result[0]}
