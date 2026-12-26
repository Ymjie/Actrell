"""Host-facing projections. Only render events at known system-owned locations."""

from ..kernel.contracts import TYPES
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


def omit_empty(row, *keys):
    for key in keys:
        if row.get(key) in (None, [], {}):
            row.pop(key, None)


def compact_work(work):
    omit_empty(work, "results", "depends_on", "inputs", "requirements", "bindings", "acceptance", "materials")
    assignment = work.get("assignment")
    if assignment:
        # The effective requirements and schema already include the role's fields.
        assignment.pop("requirements", None)
        assignment.pop("submission", None)
    else:
        work.pop("assignment", None)


def control_view(work):
    status = work["status"]
    keys = ("accepted", "instance_id", "revision", "contract_version", "check", "changed", "reused",
            "work_id", "status", "claim", "participant", "reason", "target", "business_versions", "type_version")
    result = {key: work[key] for key in keys if key in work}
    result["ref"] = work["work_id"]
    result["next"] = {"blocked": "resume", "ready": "claim", "running": "submit", "cancelled": "advance"}[status]
    if status == "running":
        result["template"] = template(work["submission"])
    return result


def business_view(data):
    rows = data.get("business")
    if not rows:
        return
    shown = data["business"] = {}
    missing = []
    for name, row in rows.items():
        value = row["value"]
        ref = "business/" + name
        info = {"ref": ref, "version": row["version"], "type": row["schema"].get("type", TYPES[type(value)])}
        full = {**info, "value": value}
        if budget.fits({**shown, name: full}, budget.BUSINESS):
            shown[name] = full
            continue
        info["characters"] = len(value) if isinstance(value, str) else budget.size(value)
        missing.append(ref)
        if budget.fits({**shown, name: info}, budget.BUSINESS):
            shown[name] = info
    budget.omitted(data, "business", len(rows), len(rows) - len(missing), refs=missing)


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
    elif partition == "business" and "default" in row["schema"]:
        if row["version"] == 1 and row["schema"]["default"] == row["value"]:
            del row["schema"]["default"]
            row["default_is_value"] = True
    elif partition in ("history", "obligations"):
        row["reason"] = annotated(guide, row["reason"])
    elif partition == "delivery" and row and "invalidated" in row:
        row["invalidated"] = annotated(guide, row["invalidated"])
    elif partition == "blockers":
        for ref, reason in row.items():
            row[ref] = annotated(guide, reason)
    elif partition == "gaps":
        row[:] = [annotated(guide, gap) for gap in row]


def limit(data, key, ref, size=20):
    rows = data.get(key)
    if not rows:
        return
    count = min(size, len(rows))
    if isinstance(rows, dict):
        shown = {}
        for name, value in rows.items():
            if len(shown) == count or not budget.fits({**shown, name: value}, budget.SUMMARY_SECTION):
                break
            shown[name] = value
    else:
        shown = rows[-count:] if key == "recent" else rows[:count]
        while shown and not budget.fits(shown, budget.SUMMARY_SECTION):
            shown.pop(0 if key == "recent" else -1)
    data[key] = shown
    budget.omitted(data, key, len(rows), len(shown), ref=ref)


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
    show_forms(guide, data, options, priority)


def show_forms(guide, data, options, priority):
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


def result_ref(result):
    return {"ref": result["result_id"], "version": result["version"], "characters": budget.size(result)}


def submission(data):
    result = data["result"]
    if data.get("check") or budget.fits(result, budget.SUBMISSION):
        return
    ref = result["result_id"]
    data["result"] = {key: value for key, value in result.items() if key != "values"}
    data["result_refs"] = {ref: result_ref(result)}
    budget.omitted(data, "result", 1, 0, ref=ref)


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
    if missing:
        data["result_refs"] = {ref: result_ref(linked[ref]) for ref in missing}
    budget.omitted(data, key, len(linked), len(included), refs=missing)


def handoff(guide, data):
    work = data.pop("resume_work", None)
    if work:
        work_view(guide, work)
        compact_work(work)
        work["ref"] = work["work_id"]
        if work["status"] == "blocked":
            work["control"] = "resume"
        if budget.fits(work, budget.RESUME):
            data["resume"] = work
        else:
            budget.omitted(data, "resume", 1, 0, ref=work["ref"])
    else:
        choices = [{"ref": row["work_id"], "participant": row["participant"], "status": row["status"]}
                   for row in data["active"] if row["status"] in ("running", "blocked")]
        if choices:
            shown = data["resume_choices"] = []
            for row in choices:
                if not budget.fits([*shown, row], budget.RESUME):
                    break
                shown.append(row)
            budget.omitted(data, "resume_choices", len(choices), len(shown), ref="works")


def summary(guide, data, *, advancing):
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
    if not advancing:
        handoff(guide, data)
    materials(data)
    limit(data, "recent", "results", 8)
    limit(data, "formal_decisions", "decisions")
    for key in ("roles", "resources", "obligations"):
        limit(data, key, key)
    business_view(data)
    for row in data["active"][:20]:
        if row["status"] == "blocked":
            row["control"] = "resume"
        row["objective"] = annotated(guide, row["objective"])
        objective = row["objective"]
        if isinstance(objective, str) and len(objective) > 240:
            row["objective"] = objective[:240] + "…"
            row["truncated"] = {"total": len(objective), "shown": 240, "ref": row["work_id"]}
    limit(data, "active", "works")
    limit(data, "ready", "contracts/claim")
    record_view(guide, "blockers", data["blockers"])
    limit(data, "blockers", "blockers")
    record_view(guide, "gaps", data["gaps"])
    limit(data, "gaps", "gaps")
    for key in ("inputs", "rules", "permissions"):
        if key in data and not budget.fits(data[key], budget.BUSINESS):
            data.pop(key)
            budget.omitted(data, key, 1, 0, ref="inputs" if key == "inputs" else "definition")
    intents = data.pop("intents")
    if advancing:
        intents = [key for key in intents if key in data.get("forms", {}) or
                   (key == "delivery" and data["delivery"] and not data["delivery"]["valid"])]
    data["operations"] = ["contracts/propose/" + key for key in intents]
    for command in ("claim", "submit"):
        if command in data["actions"]:
            data["operations"].append("contracts/" + command)
    record_view(guide, "delivery", data["delivery"])
    hints = []
    if data.get("sealed") and not data.get("check"):
        hints.append(guide.text("receipt.partial" if data.get("result_refs") else "receipt.sealed"))
    if data.get("forms") and not advancing:
        hints.append(guide.text("receipt.forms"))
    if data.get("resume") or data.get("resume_choices"):
        hints.append(guide.text("receipt.resume"))
    if data["blockers"] or "blockers" in data.get("truncated", {}):
        hints.append(guide.text("receipt.blocked"))
    if data["delivery"] and not data["delivery"]["valid"]:
        hints.append(guide.text("receipt.delivery"))
    if hints:
        data["guidance"] = hints
    if data.get("resume"):
        data["next"] = "resume" if data["resume"]["status"] == "blocked" else "submit"
    elif data["ready"]:
        data["next"] = "claim"
    elif data.get("forms"):
        data["next"] = "propose"
    omit_empty(data, "decisions", "formal_decisions", "recent", "resources", "business", "parallel",
               "free", "blockers", "permissions", "kinds")
    if "progress" in data:
        data["progress"] = {key: count for key, count in data["progress"].items() if count}
    for role in data.get("roles", {}).values():
        omit_empty(role, "requirements", "submission", "mutable")
    if advancing:
        omit_empty(data, "obligations", "active", "delivery", "deliverables")
    return data
