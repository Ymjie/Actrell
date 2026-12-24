"""Atomic version registration and replay against the original file digests."""

from pathlib import Path

from ...kernel.declarations import names
from ...kernel.errors import InvalidRequest, InvalidState, RequestConflict
from ...kernel.values import nonempty
from ..batch import row_errors


def normalize(work_item, command, row):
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


def replay(work_item, action, result, request_id):
    items = result.get("results") or [result["artifact"]]
    for item in items:
        try:
            digest = work_item.artifacts.files.digest(Path(item["path"]))
        except (ValueError, OSError) as error:
            raise RequestConflict(request_id, "file", action=action) from error
        if digest != item["digest"]:
            raise RequestConflict(request_id, "file", action=action)
    result["valid"] = not work_item.artifacts.stale([item["ref"] for item in items])
    return result


def register(work_item, call):
    args = call.params
    action = call.action
    result = []
    used = set()
    for index, row in enumerate(args["rows"]):
        with row_errors(action, index):
            if row["name"] in used:
                raise InvalidRequest("duplicate name", action=action, index=index, field="name")
            used.add(row["name"])
            item = work_item.artifacts.register(**row)
            if item["revision"] == work_item.base_revision + 1:
                work_item.changed(action, ref=item["ref"], previous=item["previous"], sources=item["sources"])
            result.append(item)
    for index, item in enumerate(result):
        if work_item.artifacts.stale([item["ref"]]):
            raise InvalidState(f"sources now stale for {item['ref']}", action=action, index=index, ref=item["ref"])
    if work_item.assignment and call.action == "publish":
        artifacts = work_item.artifacts
        result = [
            {
                **item,
                "sources": [key for key in item["sources"] if artifacts.visible(artifacts.items[key])],
            }
            for item in result
        ]
    payload = {"results": result} if args["batch"] else {"artifact": result[0]}
    return work_item.response(**payload, reused=False)
