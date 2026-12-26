"""Host-facing projections. Only render events at known system-owned locations."""

from itertools import islice

from .forms import template
from .schema import object_schema


def explain(guide, event):
    if not isinstance(event, dict):
        return event
    return guide.text(event["code"], ref=event.get("ref"), **event.get("parameters", {}))


def annotated(guide, event):
    if isinstance(event, dict):
        return {**event, "message": explain(guide, event)}
    return event


def work_view(guide, work):
    work["objective"] = annotated(guide, work["objective"])
    if "disposition" in work:
        outcome = work["disposition"]
        outcome["reason"] = annotated(guide, outcome["reason"])
    fields = work.pop("submission")
    work["template"] = template(fields)
    work["submission_schema"] = object_schema(fields)


def record_view(guide, partition, row):
    if partition == "works":
        work_view(guide, row)
    elif partition in ("history", "obligations"):
        row["reason"] = annotated(guide, row["reason"])
    elif partition == "delivery" and row and "invalidated" in row:
        row["invalidated"] = annotated(guide, row["invalidated"])
    elif partition == "gaps":
        row[:] = [annotated(guide, gap) for gap in row]


def limit(data, key, ref, size=20):
    rows = data.get(key)
    if not rows or len(rows) <= size:
        return
    data.setdefault("truncated", {})[key] = {"total": len(rows), "shown": size, "ref": ref}
    if isinstance(rows, dict):
        data[key] = dict(islice(rows.items(), size))
    else:
        data[key] = rows[-size:] if key == "recent" else rows[:size]


def summary(guide, data):
    ready = set(data["ready"])

    def priority(work):
        if work["work_id"] in ready:
            return 0 if work["kind"] == "review" else 1
        if work["work_id"] in data["blockers"] or work["status"] == "running":
            return 2
        return 3

    data["active"].sort(key=priority)
    data["ready"] = [row["work_id"] for row in data["active"] if row["work_id"] in ready]
    limit(data, "active", "works")
    limit(data, "ready", "contracts/claim")
    limit(data, "gaps", "gaps")
    limit(data, "recent", "results", 8)
    limit(data, "formal_decisions", "decisions")
    for key in ("roles", "resources", "business", "obligations"):
        limit(data, key, key)
    for row in data["active"]:
        row["objective"] = annotated(guide, row["objective"])
        objective = row["objective"]
        if isinstance(objective, str) and len(objective) > 240:
            row["objective"] = objective[:240] + "…"
            row["truncated"] = {"total": len(objective), "shown": 240, "ref": row["work_id"]}
    record_view(guide, "gaps", data["gaps"])
    data["blockers"] = {ref: annotated(guide, value) for ref, value in data["blockers"].items()}
    data["operations"] = ["contracts/propose/" + key for key in data.pop("intents")]
    for command in ("claim", "submit"):
        if command in data["actions"]:
            data["operations"].append("contracts/" + command)
    record_view(guide, "delivery", data["delivery"])
    hints = []
    if data.get("sealed") and not data.get("check"):
        hints.append(guide.text("receipt.sealed"))
    if data.get("memory"):
        hints.append(guide.text("receipt.resume"))
    if data["blockers"]:
        hints.append(guide.text("receipt.blocked"))
    if data["delivery"] and not data["delivery"]["valid"]:
        hints.append(guide.text("receipt.delivery"))
    if hints:
        data["guidance"] = hints
    return data
