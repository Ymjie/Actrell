"""Validate a homogeneous set of registrations against one mutable transaction."""

from pathlib import Path

from .declarations import names
from .state import nonempty

FIELDS = {
    "add-input": {"name", "path", "format"},
    "publish": {"name", "path", "format", "sources"},
    "evidence": {"criterion", "basis", "refs", "receipt"},
}


def normalize(work_item, command, row):
    if not isinstance(row, dict) or row.keys() - FIELDS[command]:
        raise ValueError(f"expected fields in {sorted(FIELDS[command])}")
    if command == "evidence":
        receipt = row.get("receipt")
        return {
            "criterion": nonempty(row.get("criterion")),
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
    work_item.authorize("manage")
    if row["criterion"] not in work_item.data["acceptance"]:
        raise ValueError("unknown acceptance criterion")
    refs = row["refs"]
    if not refs and not row["receipt"] and work_item.data["expected"]:
        raise ValueError("file evidence requires explicit --ref or --receipt")
    if row["receipt"] and row["receipt"] not in work_item.accepted():
        raise ValueError("expected a current accepted receipt")
    item = {
        **row,
        "digests": {key: work_item.artifacts.require(key)["digest"] for key in work_item.evidence_refs(row)},
        "actor": work_item.actor["id"],
        "stage": work_item.stage["id"],
    }
    for existing in work_item.data["evidence"]:
        if all(existing[k] == value for k, value in item.items()):
            return existing
    item["revision"] = work_item.base_revision + 1
    work_item.data["evidence"].append(item)
    return item


def register(work_item, args):
    action = args.command
    rows = []
    for index, raw in enumerate(args.rows):
        try:
            rows.append(normalize(work_item, action, raw))
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError(f"{action}[{index}]: {error}") from error
    saved = work_item.replay(args.request_id, action, rows)
    if saved:
        result = saved["result"]
        if action == "evidence":
            valid = all(work_item.valid_evidence(item, work_item.accepted()) for item in result)
        else:
            for item in result:
                if work_item.artifacts.files.digest(Path(item["path"])) != item["digest"]:
                    raise ValueError("request ID conflict: file content changed")
            valid = not work_item.artifacts.stale([item["ref"] for item in result])
        return work_item.response(
            reused=True,
            valid=valid,
            committed_revision=saved["revision"],
            committed_stage=saved["stage"],
            **response_items(work_item, args, result),
        )
    result = []
    used = set()
    original_count = len(work_item.data["artifacts"]) + len(work_item.data["evidence"])
    for index, row in enumerate(rows):
        try:
            if action == "evidence":
                item = evidence(work_item, row)
            else:
                if row["name"] in used:
                    raise ValueError(f"duplicate name: {row['name']}")
                used.add(row["name"])
                item = work_item.artifacts.register(**row)
            result.append(item)
        except (OSError, ValueError) as error:
            raise ValueError(f"{action}[{index}]: {error}") from error
    if action != "evidence":
        for index, item in enumerate(result):
            if work_item.artifacts.stale([item["ref"]]):
                raise ValueError(f"{action}[{index}]: sources now stale for {item['ref']}")
    if args.request_id or len(work_item.data["artifacts"]) + len(work_item.data["evidence"]) != original_count:
        work_item.changed(action, count=len(rows))
    work_item.remember(args.request_id, action, rows, result)
    return work_item.response(**response_items(work_item, args, result), reused=False)


def response_items(work_item, args, result):
    if work_item.assignment and args.command == "publish":
        artifacts = work_item.artifacts
        result = [
            {
                **item,
                "sources": [key for key in item["sources"] if artifacts.visible(artifacts.items[key])],
            }
            for item in result
        ]
    if args.batch:
        return {"results": result}
    key = "evidence" if args.command == "evidence" else "artifact"
    return {key: result[0]}
