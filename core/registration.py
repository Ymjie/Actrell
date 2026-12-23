"""Validate a homogeneous set of registrations against one mutable transaction."""

from pathlib import Path

from .declarations import names
from .state import nonempty

FIELDS = {
    "add-input": {"name", "path", "format"},
    "publish": {"name", "path", "format", "sources"},
    "evidence": {"criterion", "basis", "refs", "receipt"},
}


def normalize(goal, command, row):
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
        root, resolved = goal.artifacts.output_location(path)
        path = str(resolved.relative_to(root))
    return {
        "name": nonempty(row.get("name")),
        "fmt": nonempty(row.get("format")),
        "raw": path,
        "sources": names(row.get("sources", []), "sources"),
        "original": original,
    }


def evidence(goal, row):
    goal.authorize("manage")
    if row["criterion"] not in goal.data["acceptance"]:
        raise ValueError("unknown acceptance criterion")
    refs = row["refs"]
    if not refs and not row["receipt"] and goal.data["expected"]:
        raise ValueError("file evidence requires explicit --ref or --receipt")
    if row["receipt"] and row["receipt"] not in goal.accepted():
        raise ValueError("expected a current accepted receipt")
    item = {
        **row,
        "digests": {key: goal.artifacts.require(key)["digest"] for key in goal.evidence_refs(row)},
        "actor": goal.actor["id"],
        "stage": goal.stage["id"],
    }
    for existing in goal.data["evidence"]:
        if all(existing[k] == value for k, value in item.items()):
            return existing
    item["revision"] = goal.base_revision + 1
    goal.data["evidence"].append(item)
    return item


def register(goal, args):
    action = args.command
    rows = []
    for index, raw in enumerate(args.rows):
        try:
            rows.append(normalize(goal, action, raw))
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError(f"{action}[{index}]: {error}") from error
    saved = goal.replay(args.request_id, action, rows)
    if saved:
        result = saved["result"]
        if action == "evidence":
            valid = all(goal.valid_evidence(item, goal.accepted()) for item in result)
        else:
            for item in result:
                if goal.artifacts.files.digest(Path(item["path"])) != item["digest"]:
                    raise ValueError("request ID conflict: file content changed")
            valid = not goal.artifacts.stale([item["ref"] for item in result])
        return goal.response(
            reused=True,
            valid=valid,
            committed_revision=saved["revision"],
            committed_stage=saved["stage"],
            **response_items(goal, args, result),
        )
    result = []
    used = set()
    original_count = len(goal.data["artifacts"]) + len(goal.data["evidence"])
    for index, row in enumerate(rows):
        try:
            if action == "evidence":
                item = evidence(goal, row)
            else:
                if row["name"] in used:
                    raise ValueError(f"duplicate name: {row['name']}")
                used.add(row["name"])
                item = goal.artifacts.register(**row)
            result.append(item)
        except (OSError, ValueError) as error:
            raise ValueError(f"{action}[{index}]: {error}") from error
    if action != "evidence":
        for index, item in enumerate(result):
            if goal.artifacts.stale([item["ref"]]):
                raise ValueError(f"{action}[{index}]: sources now stale for {item['ref']}")
    if args.request_id or len(goal.data["artifacts"]) + len(goal.data["evidence"]) != original_count:
        goal.changed(action, count=len(rows))
    goal.remember(args.request_id, action, rows, result)
    return goal.response(**response_items(goal, args, result), reused=False)


def response_items(goal, args, result):
    if goal.assignment and args.command == "publish":
        result = [
            {
                **item,
                "sources": [key for key in item["sources"] if goal.artifacts.visible(goal.artifacts.items[key])],
            }
            for item in result
        ]
    if args.batch:
        return {"results": result}
    key = "evidence" if args.command == "evidence" else "artifact"
    return {key: result[0]}
