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
    result["stale"] = work.artifacts.stale(work.artifacts.active_inputs(member))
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
    if len(sources) > 1:
        result["source_choices"] = sources
        missing["publish"].append("source")
    if not rows:
        return
    if len(sources) > 1:
        missing["publish"] = ["source"]
    else:
        missing.pop("publish", None)
    for row in rows:
        row["sources"] = sources if len(sources) == 1 else []
    publication = {"rows": rows}
    if len(rows) > 1:
        publication["request_id"] = "outputs-" + signature([rows, sources])[:24]
    result["publication"] = publication
