"""Authoritative availability, operation contracts and read-only decision facts."""

from collections import Counter
from itertools import islice

from . import changes, obligations, organization
from .contracts import retained_fields
from .definition import ensure
from .ledger import ACTIVE, ticket
from .storage import PARTITIONS
from .work import CANCEL, PROPOSAL

CAPABILITIES = ("review", "identity", "coverage", "references", "capacity", "roles",
                "organization", "authority", "obligation", "dependencies")
PAGE = 20
COLLECTIONS = ("roles", "works", "results", *PARTITIONS)

def enabled(flow):
    present = set()
    if flow.roles:
        present.add("roles")
    if flow.definition["dynamic_roles"]:
        present.add("organization")
    if flow.doc["parallel"] or flow.doc["resources"]:
        present.add("capacity")
    if flow.end.get("covers"):
        present.add("coverage")
    if flow.end.get("references"):
        present.add("references")
    if flow.definition.get("permissions") or flow.definition.get("approvals"):
        present.add("authority")
    if flow.doc["obligations"]:
        present.add("obligation")
    for spec in (*flow.definition["kinds"].values(), *flow.doc["work_types"].values()):
        if spec.get("review") or spec.get("reviewer"):
            present.add("review")
        if spec.get("key"):
            present.add("identity")
    for work in flow.works.values():
        if work.get("review") or work["kind"] == "review":
            present.add("review")
        if work.get("depends_on"):
            present.add("dependencies")
    return sorted(present)


def available_kinds(flow):
    names = dict.fromkeys([*flow.definition["kinds"], *flow.doc["work_types"]])
    return [name for name in names if not flow.kind_blocker(name)]


def intents(flow):
    if flow.doc["sealed"]:
        return []
    available = [key for key in changes.SCHEMAS if changes.permission(flow.definition, key)]
    if not flow.exclusive() and (flow.definition["open"] or available_kinds(flow)):
        available.insert(0, "work")
    if any(w["status"] in ("queued", "ready") for w in flow.works.values()):
        available.append("cancel")
    return available


def proposal_contract(intent):
    if intent == "work":
        fields = PROPOSAL
    elif intent == "cancel":
        fields = CANCEL
    else:
        fields = changes.schema(intent)
    return {"operation": "propose", "intent": intent, "fields": fields,
            "wrapper": None if intent == "work" else intent}


def options(flow, intent):
    form = {}
    if intent == "delivery" and flow.doc["delivery"]:
        form["version"] = flow.doc["delivery"]["version"]
    if intent == "work":
        roles = [name for name, row in flow.roles.items() if row.get("status", "active") == "active"]
        kinds = available_kinds(flow)
        bindings = {}
        for name in kinds:
            spec = flow.spec(name)
            automatic = {key: spec[key] for key in ("role", "reviewer", "review", "bind") if spec.get(key)}
            role = flow.roles.get(spec.get("role"), {})
            fields = {**role.get("submission", {}), **spec.get("submission", {})}
            declared = [key for key in fields if key not in spec.get("bind", {})]
            if declared:
                automatic["declared"] = declared
            versions = {source: flow.doc["business"][source.removeprefix("business/")]["version"]
                        for source in spec.get("bind", {}).values()
                        if source.startswith("business/") and source not in flow.doc["inputs"]
                        and source.removeprefix("business/") in flow.doc["business"]}
            if versions:
                automatic["versions"] = versions
            if automatic:
                bindings[name] = automatic
        form.update(available_roles=roles, dynamic_kind_allowed=flow.definition["open"],
                    available_kinds=kinds, automatic=bindings)
    if intent == "obligation":
        pending = (row for row in flow.doc["obligations"].values() if row["status"] not in ("withdrawn", "satisfied"))
        form["pending"] = [{key: row[key] for key in ("name", "version", "submission")}
                           for row in pending]
    if intent in changes.SCHEMAS:
        form.update(authorized=changes.permission(flow.definition, intent),
                    approval=flow.definition.get("approvals", {}).get(intent))
    return form


def operation(flow, intent):
    ensure(intent in intents(flow), "ref", "unavailable operation")
    form = {**proposal_contract(intent), **options(flow, intent)}
    if intent == "resource":
        form.update(ceiling=flow.definition.get("ceiling"), current=flow.doc["parallel"])
    if intent in changes.PARTITIONS:
        rows = flow.doc[changes.PARTITIONS[intent]]
        form["versions"] = {name: row["version"] for name, row in rows.items()}
    form["current_results"] = [ref for ref in reversed(flow.results) if flow.current(ref, {})]
    return form


def repair(flow, error, args):
    params = error.violation["parameters"]
    intent = params.get("intent", "work")
    if intent not in intents(flow):
        return
    form = operation(flow, intent)
    params.update(intent=intent, form=form)
    if not isinstance(args, dict):
        return
    data = args.get(intent, {}) if form["wrapper"] or intent in args else args
    if form["wrapper"] and isinstance(data, dict) and "by" in args and "by" not in data:
        data = {**data, "by": args["by"]}
    retained = retained_fields(form["fields"], data, error)
    values = {key: node["value"] for key, node in retained.items() if "value" in node}
    if intent == "work" and error.code == "request.contract_conflict":
        extra = values.get("submission", {})
        if isinstance(extra, dict):
            extra.pop(error.field, None)
            if not extra:
                values.pop("submission", None)
    form["values"] = values
    if intent not in changes.SCHEMAS:
        return
    allowed = form["authorized"]
    if intent == "obligation" and values.get("action") == "withdraw":
        grant = flow.definition.get("permissions", {}).get("withdraw", True)
        if grant is not True:
            allowed = grant if allowed is True else [actor for actor in allowed if grant and actor in grant]
            form["authorized"] = allowed
    if allowed is not True and (not allowed or values.get("by") not in allowed):
        values.pop("by", None)
    values.pop("version", None)
    name = values.get("name", form["fields"].get("name", {}).get("default"))
    if name in form.get("versions", {}):
        form["version"] = form["versions"][name]
    if intent == "obligation" and values.get("action") == "satisfy":
        row = flow.doc["obligations"].get(name)
        if row:
            form["judgment"] = row["submission"]
            judgment = values.pop("judgment", None)
            form["answers"] = retained_fields(row["submission"], judgment, error, lambda ref: flow.current(ref, {}),
                                              prefix="obligation.judgment.")
    for key in ("basis", "results"):
        if key in values and not all(flow.current(ref, {}) for ref in values[key]):
            del values[key]


def claim_candidates(flow):
    rows = []
    blockers = {}
    free = flow.slots()
    for work in flow.works.values():
        if work["status"] != "ready":
            continue
        ref = work["work_id"]
        if not free or not organization.available(flow, work):
            blockers[ref] = {"code": "work.capacity"}
            continue
        members, excluded = flow.claim_rules(work)
        row = {k: work[k] for k in ("work_id", "kind", "role", "target") if k in work}
        if members is not None:
            row["participants"] = [name for name in members if name not in excluded]
            if not row["participants"]:
                blockers[ref] = {"code": "work.independence"}
                continue
        if excluded:
            row["exclude"] = sorted(excluded)
        if "target" in work:
            row["author"] = flow.results[work["target"]]["author"]
        if "approval" in work:
            row["approval"] = work["approval"]["intent"]
        rows.append(row)
    return rows, blockers


def proposal_options(flow, proposals, pending):
    choices = {}
    for intent in proposals:
        if intent == "role" and not flow.definition["dynamic_roles"]:
            continue
        if intent == "obligation" and not pending:
            continue
        if intent in ("work", "role", "obligation", "delivery"):
            choices[intent] = options(flow, intent)
    if "delivery" in choices:
        current = [ref for ref in reversed(flow.results) if flow.current(ref, {})]
        choices["delivery"]["current_results"] = [ref for ref in current if flow.results[ref]["kind"] != "review"]
        choices["delivery"]["reviews"] = [ref for ref in current if flow.results[ref]["kind"] == "review"]
    return choices


def after_submission(flow, result):
    """Freeze a delivery option when the last business result was adopted."""
    if result.get("outcome") not in ("adopted", "approved") or "intent" in result:
        return
    if not changes.permission(flow.definition, "delivery") or any(w["status"] in ACTIVE for w in flow.works.values()):
        return
    if any(obligations.status(flow, row) not in ("withdrawn", "satisfied")
           for row in flow.doc["obligations"].values()):
        return
    result["proposal_options"] = proposal_options(flow, ["delivery"], {})


def linked_results(document, response):
    """Only dereference immutable records named by this revision, outside saved receipts."""
    if response.get("sealed") and not response.get("check"):
        refs = response["deliverables"]
    else:
        works = response.get("works", [])
        if "resume_work" in response:
            works = [response["resume_work"]]
        refs = [work["target"] for work in works if "target" in work]
        refs.extend(ref for work in works for ref in work.get("materials", []))
    if refs:
        response["linked_results"] = {ref: document["results"][ref] for ref in refs if ref in document["results"]}
    return response


def advance(flow):
    gaps = [] if flow.doc["sealed"] else flow.advance()
    return {**facts(flow, gaps), "completed": flow.doc["sealed"] is not None}


def work_blockers(flow, active, blockers):
    for work in active:
        reason = work.get("reason") or obligations.unmet(flow, work)
        if reason:
            blockers[work["work_id"]] = reason
    return blockers


def facts(flow, gaps=None):
    doc = flow.doc
    definition = flow.definition
    sealed = doc["sealed"] is not None
    progress = Counter({key: 0 for key in sorted(ACTIVE | {"done"})})
    progress.update(w["status"] for w in flow.works.values())
    active = [w for w in flow.works.values() if w["status"] in ACTIVE]
    actions = ["context", "memory"]
    proposals = intents(flow)
    candidates, blockers = claim_candidates(flow)
    claimable = [row["work_id"] for row in candidates]
    if not sealed:
        actions.append("advance")
        if proposals:
            actions.append("propose")
        if claimable:
            actions.append("claim")
        if progress["running"] or progress["blocked"]:
            actions.append("submit")
    advancing = gaps is not None
    if not advancing:
        gaps = [] if sealed else flow.gaps()
    candidate = doc["delivery"] or {}
    pending = {k: obligations.status(flow, v) for k, v in doc["obligations"].items()
               if v["status"] not in ("withdrawn", "satisfied")}
    shown = [{k: w[k] for k in ("work_id", "kind", "role", "objective", "status", "participant", "reason", "target")
              if k in w} for w in active]
    work_blockers(flow, active, blockers)
    result = {
        "candidates": candidates, "proposal_options": proposal_options(flow, proposals, pending),
        "contract_version": doc["contract_version"], "progress": progress, "active": shown,
        "free": flow.slots() if doc["parallel"] else None, "gaps": gaps, "actions": actions,
        "obligations": pending, "blockers": blockers, "ready": claimable, "intents": proposals,
        "decisions": [w["work_id"] for w in active if w["kind"] == "review"],
        "delivery": doc["delivery"], "sealed": sealed,
        "deliverables": candidate.get("results", []) if candidate.get("valid") else [],
    }
    if advancing:
        return result
    recent = [{**{key: row[key] for key in ("result_id", "kind", "work_id", "author", "version")},
               "current": flow.current(row["result_id"], {})} for row in flow.results.values()]
    return {
        **result, "goal": definition["goal"], "inputs": doc["inputs"], "rules": definition["rules"],
        "roles": flow.roles, "dynamic_roles": definition["dynamic_roles"], "open": definition["open"],
        "kinds": list(dict.fromkeys([*definition["kinds"], *doc["work_types"]])),
        "completion": flow.end, "parallel": doc["parallel"], "resources": doc["resources"],
        "permissions": definition["permissions"], "business": doc["business"],
        "formal_decisions": doc["decisions"], "recent": recent,
        "definition_revision": doc["definition_revision"], "definition_id": doc["definition_id"],
    }


def detail_row(flow, partition, row):
    if partition == "works":
        return ticket(row)
    if partition == "obligations":
        return {**row, "status": obligations.status(flow, row)}
    return row


def details(flow, ref, offset, limit):
    doc = flow.doc
    ensure(isinstance(ref, str) and ref, "ref", "expected reference")
    if ref.startswith("contracts/propose/"):
        return {"detail": operation(flow, ref.split("/", 2)[2])}
    if ref == "contracts/claim":
        candidates, _ = claim_candidates(flow)
        return {"detail": {"operation": "claim", "ready": [row["work_id"] for row in candidates],
                           "claimable": candidates}}
    if ref == "contracts/submit":
        return {"detail": {"operation": "submit", "controls": ["block", "resume", "release", "cancel"]}}
    if ref == "blockers":
        active = (w for w in flow.works.values() if w["status"] in ACTIVE)
        _, blockers = claim_candidates(flow)
        return {"detail": work_blockers(flow, active, blockers)}
    if ref == "gaps":
        return {"detail": [] if doc["sealed"] else flow.gaps()}
    if ref == "original":
        return {"detail": doc["bundle"]["original"]}
    if ref in ("definition", "state", "inputs", "delivery"):
        return {"detail": doc[ref]}
    if ref in COLLECTIONS:
        ensure(type(offset) is int and 0 <= offset <= len(doc[ref]), "offset", "invalid page offset")
        ensure(type(limit) is int and 1 <= limit <= 200, "limit", "expected 1..200")
        rows = {key: detail_row(flow, ref, row)
                for key, row in islice(doc[ref].items(), offset, offset + limit)}
        return {"partition": ref, "detail": rows, "total": len(doc[ref]),
                "next_offset": offset + limit if offset + limit < len(doc[ref]) else None}
    for key in ("works", "results", "history"):
        if ref in doc[key]:
            return {"partition": key, "detail": detail_row(flow, key, doc[key][ref])}
    category, _, name = ref.partition("/")
    category = changes.PARTITIONS.get(category, category)
    ensure(category in COLLECTIONS and name in doc[category], "ref", "unknown reference",
           code="context.ref", ref=ref)
    return {"partition": category, "detail": detail_row(flow, category, doc[category][name])}
