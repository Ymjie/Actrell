"""Host-facing projections. Keep business data opaque except at known event locations."""

from itertools import islice

from .forms import template


def compact(value, depth=0):
    if isinstance(value, str) and len(value) > 240:
        return value[:240] + "…"
    if isinstance(value, (list, dict)):
        if depth == 3:
            return {"count": len(value)}
        limit = 20 if depth == 0 else 5
        if isinstance(value, dict):
            return {k: compact(v, depth + 1) for k, v in islice(value.items(), limit)}
        return [compact(v, depth + 1) for v in value[:limit]]
    return value


def explain(guide, event):
    if not isinstance(event, dict):
        return event
    return guide.text(event["code"], ref=event.get("ref"), **event.get("parameters", {}))


def work_view(guide, work):
    work["objective"] = explain(guide, work["objective"])
    if "disposition" in work:
        outcome = work["disposition"]
        outcome["reason"] = explain(guide, outcome["reason"])
    work["template"] = template(work["submission"])


def record_view(guide, partition, row):
    if partition == "works":
        work_view(guide, row)
    elif partition in ("history", "obligations"):
        row["reason"] = explain(guide, row["reason"])
    elif partition == "delivery" and row and "invalidated" in row:
        row["invalidated"] = explain(guide, row["invalidated"])


def summary(guide, data):
    data.pop("ready", None)
    data["active"] = data["active"][:20]
    data["kinds"] = data["kinds"][:20]
    data["changes"] = data["changes"][-6:]
    data["recent"] = data["recent"][-8:]
    data["history"] = data["history"][-5:]
    data["gaps"] = [explain(guide, gap) for gap in data["gaps"]]
    for key in ("inputs", "rules", "roles", "completion", "resources", "business", "formal_decisions"):
        data[key] = compact(data[key])
    for row in data["active"] + data["recent"]:
        row["objective"] = compact(explain(guide, row["objective"]))
        if "summary" in row:
            row["summary"] = compact(row["summary"], 2)
    for row in data["history"]:
        row["reason"] = compact(explain(guide, row["reason"]))
    data["blockers"] = {ref: explain(guide, value) for ref, value in data["blockers"].items()}
    operations = {"contracts/propose/" + key: guide.text("operation." + key) for key in data.pop("intents")}
    for command in ("claim", "submit"):
        if command in data["actions"]:
            operations["contracts/" + command] = guide.text("operation." + command)
    data["operations"] = operations
    record_view(guide, "delivery", data["delivery"])
    hints = []
    if data.get("completed"):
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
