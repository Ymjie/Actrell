"""Member task information, independent of the host's command syntax."""

from pathlib import Path

from .state import signature


def pending_outputs(work, produced):
    member = work.assignment
    root = Path(member["output_dir"])
    occupied = {Path(path) for path in produced.values()}
    reserved = {Path(spec["path"]) for spec in member["outputs"]}
    for spec in member["outputs"]:
        ref = work.artifacts.latest.get(spec["name"])
        if ref in produced:
            item = work.artifacts.items[ref]
            if (item["actor"] == work.actor["id"] and item["format"] == spec["format"]
                    and not work.artifacts.stale([ref])):
                continue
        # Registered paths belong to immutable versions, even after their sources change.
        path = original = Path(spec["path"])
        version = 1
        while root / path in occupied or (path != original and path in reserved):
            version += 1
            path = original.with_stem(f"{original.stem}-v{version}")
        reserved.add(path)
        yield {**spec, "path": str(path)}


def member_task(work, result):
    member = work.assignment
    fields = ("role", "responsibility", "question", "constraints", "inputs", "output_dir", "supersede",
              "task_key", "outputs")
    result.update({key: member[key] for key in fields})
    if "evidence" in result["actions"]:
        result["acceptance"] = work.criteria
    stale = [ref for ref in work.artifacts.active_inputs(member) if work.artifacts.stale([ref])]
    result["stale"] = bool(stale)
    if stale:
        result["stale_inputs"] = stale
    produced = {
        ref: item["path"] for ref, item in work.artifacts.items.items()
        if ref not in member["inputs"] and work.artifacts.visible(item)
    }
    result["produced"] = produced
    if "publish" not in result["actions"]:
        return

    sources = [ref for ref in member["inputs"] if ref not in member["supersede"]]
    sources.extend(ref for ref in produced if work.artifacts.items[ref]["actor"] != work.actor["id"])
    rows = list(pending_outputs(work, produced))
    missing = result["missing"]
    if rows:
        missing.pop("publish", None)
    if len(sources) > 1:
        result["source_choices"] = sources
        missing.setdefault("publish", []).append("source")
    if not rows:
        return
    for row in rows:
        row["sources"] = sources if len(sources) == 1 else []
    publication = {"rows": rows}
    if len(rows) > 1:
        publication["request_id"] = "outputs-" + signature([rows, sources])[:24]
    result["publication"] = publication


def changes(previous, current, *, brief=False):
    """Compare two caller-visible projections. Only the current one authorizes work."""
    if previous is None or current.get("stop") or current.get("pending"):
        return current
    if (not isinstance(previous, dict) or previous.get("work_id") != current["work_id"]
            or previous.get("actor") != current.get("actor") or not current.get("actor")
            or current["actor"]["id"] == "main" or "changes" in previous
            or type(previous.get("revision")) is not int or previous["revision"] > current["revision"]
            or previous.get("architecture") != current.get("architecture")):
        raise ValueError("expected a previous context for this member and architecture instance")
    header = ("work_id", "actor", "current_stage", "revision", "status")
    result = {key: current[key] for key in header}
    result["changes"] = {
        key: value for key, value in current.items()
        if key not in header and (key not in previous or previous[key] != value)
    }
    removed = previous.keys() - current.keys()
    if brief:
        removed -= {"instructions", "allowed", "extensions"}
    result["removed"] = sorted(removed)
    return result
