"""Host-facing projections. Only render events at known system-owned locations."""

from itertools import islice

from . import budget, forms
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


def shortcuts(guide, data):
    candidates = data.pop("candidates", [])
    if candidates:
        by_id = {row["work_id"]: row for row in candidates}
        shown = data["claimable"] = []
        for key in data["ready"]:
            if len(shown) == 5:
                break
            row = forms.claim(guide, by_id[key])
            if budget.fits([*shown, row], budget.CANDIDATES):
                shown.append(row)
        budget.omitted(data, "claimable", len(candidates), len(shown), ref="contracts/claim")

    options = data.pop("proposal_options", {})
    if not options:
        return
    priority = []
    if "obligation" in options:
        priority.append("obligation")
    delivery = options.get("delivery", {})
    candidate = data["delivery"]
    if "delivery" in options and (candidate or delivery.get("current_results")) and not (candidate or {}).get("valid"):
        priority.append("delivery")
    if (not data["active"] or data["blockers"]) and "delivery" not in priority:
        priority.extend(key for key in ("work", "role") if key in options)
    shown = {}
    for intent in priority:
        if len(shown) == 2:
            break
        form = forms.compact(guide, intent, options[intent])
        if budget.fits({**shown, intent: form}, budget.FORMS):
            shown[intent] = form
    if shown:
        data["forms"] = shown
    missing = ["contracts/propose/" + key for key in priority if key not in shown]
    budget.omitted(data, "forms", len(priority), len(shown), refs=missing)


def materials(data):
    linked = data.pop("linked_results", {})
    if not linked:
        return
    sealed = data.get("sealed")
    key = "delivered_results" if sealed else "material_results"
    maximum = budget.DELIVERY if sealed else budget.REVIEW
    included = data[key] = {}
    for ref, result in linked.items():
        if budget.fits({**included, ref: result}, maximum):
            included[ref] = result
    missing = [ref for ref in linked if ref not in included]
    budget.omitted(data, key, len(linked), len(included), refs=missing)


def handoff(guide, data):
    work = data.pop("resume_work", None)
    if work:
        work_view(guide, work)
        work["ref"] = work["work_id"]
        if work["status"] == "blocked":
            work["control"] = "resume"
        if budget.fits(work, budget.RESUME):
            data["resume"] = work
        else:
            budget.omitted(data, "resume", 1, 0, ref=work["ref"])
    elif data.get("memory"):
        choices = [{"ref": row["work_id"], "participant": row["participant"], "status": row["status"]}
                   for row in data["active"] if row["status"] in ("running", "blocked")]
        if choices:
            shown = data["resume_choices"] = []
            for row in choices:
                if not budget.fits([*shown, row], budget.RESUME):
                    break
                shown.append(row)
            budget.omitted(data, "resume_choices", len(choices), len(shown), ref="works")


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
    shortcuts(guide, data)
    handoff(guide, data)
    materials(data)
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
    if data.get("forms"):
        hints.append(guide.text("receipt.forms"))
    if data.get("memory"):
        hints.append(guide.text("receipt.resume"))
    if data["blockers"]:
        hints.append(guide.text("receipt.blocked"))
    if data["delivery"] and not data["delivery"]["valid"]:
        hints.append(guide.text("receipt.delivery"))
    if hints:
        data["guidance"] = hints
    return data
