"""Versioned changes to formal records, optionally gated by independent work."""

from datetime import datetime, timezone

from . import delivery, obligations, organization
from .capabilities import REVIEW
from .contracts import contract, parse, validate
from .definition import NAMES, TEXT, ensure
from .idempotency import signature
from .ledger import ticket
from .values import canonical, plain

VERSION = {"type": "integer", "minimum": 1, "required": False}
META = {
    "by": {**TEXT, "default": "host", "description": "提议人"},
    "reason": {**TEXT, "required": False, "description": "变更理由"},
    "basis": {**NAMES, "default": [], "description": "作为依据的当前成果编号"},
    "version": {**VERSION, "description": "更新已有对象时填写其当前版本"},
}
SCHEMAS = {
    **organization.SCHEMAS,
    "delivery": delivery.SCHEMA,
    "obligation": obligations.SCHEMA,
    "business": {"name": TEXT, "value": {}, "schema": {"type": "object", "required": False,
                 "description": "新分区的单个字段规格，省略时接受任意 JSON"}},
    "decision": {"name": TEXT, "value": {}, "reason": TEXT},
}
PARTITIONS = {"obligation": "obligations", "business": "business", "decision": "decisions", "role": "roles",
              "work_type": "work_types", "resource": "resources"}


def schema(intent):
    return contract({**META, **SCHEMAS[intent]})


def permission(definition, intent):
    grants = definition.get("permissions", {})
    if intent == "delivery":
        return not definition["completion"].get("final") and grants.get(intent, True)
    if intent == "role":
        default = definition["dynamic_roles"] or any(role.get("mutable") for role in definition["roles"].values())
    elif intent == "resource":
        default = False
    else:
        default = definition["open"] or (intent == "business" and bool(definition.get("business")))
    return grants.get(intent, default)


def record(doc, intent, name, before, after, request, reviewer=None):
    log = doc["history"]
    ref = f"H{len(log) + 1}"
    entry = {"ref": ref, "intent": intent, "name": name, "before": before, "after": after,
             "by": request["by"], "basis": request["basis"], "reviewer": reviewer,
             "reason": request.get("reason") or request.get("rationale") or f"{intent} · {name}",
             "time": datetime.now(timezone.utc).isoformat(), "revision": doc.get("revision", 0) + 1}
    log[ref] = plain(entry)
    return ref


def apply(flow, intent, data, reviewer=None):
    if intent == "delivery":
        return delivery.candidate(flow, data)
    doc = flow.doc
    name = data["name"]
    partition = doc[PARTITIONS[intent]]
    before = partition.get(name)
    version = before["version"] if before else None
    ensure(data.get("version") == version, "version", f"expected {version} for {name}, reload context", "revision_conflict")
    row = {"name": name, "version": (version or 0) + 1}
    if intent == "obligation":
        row = {**obligations.update(flow, data, before), **row}
    elif intent in organization.SCHEMAS:
        row = {**organization.update(flow, intent, data, before), **row}
    elif intent == "business":
        declared = flow.definition.get("business", {})
        ensure(flow.definition["open"] or name in declared or flow.definition["permissions"].get("business"),
               "name", "undeclared business partition")
        previous = before["schema"] if before else declared.get(name)
        spec = contract({name: data.get("schema", previous or {})})[name]
        ensure(previous is None or canonical(previous) == canonical(spec), "schema", "immutable business contract")
        row["schema"] = spec
        row["value"] = validate(data["value"], spec, "value", lambda ref: flow.current(ref, {}))
    else:
        row.update(value=data["value"], reason=data["reason"], basis=data["basis"], by=data["by"])
    partition[name] = row
    if intent == "obligation":
        obligations.validate_graph(flow)
        flow.hooks.call("validate_obligation", doc, obligation=row, change=data, participant=data["by"])
    organization.refresh(flow, intent, row)
    return name, before, row


def baseline(flow):
    return signature("approval", [flow.state, len(flow.doc["history"]), len(flow.works)])


def change(flow, intent, payload, *, approval=None):
    data = parse(schema(intent), payload)
    actor = data["by"]
    ensure(actor.strip() == actor and actor, "by", "expected participant name")
    allowed = permission(flow.definition, intent)
    ensure(allowed is True or allowed and actor in allowed, intent, "change not authorized", "permission")
    for ref in data["basis"]:
        ensure(flow.current(ref, {}), "basis", f"unknown or stale reference: {ref}", "stale_reference")
    if "name" in data:
        ensure(data["name"].strip() == data["name"] and data["name"], "name", "invalid name")
    approval_role = flow.definition.get("approvals", {}).get(intent)
    independent = False
    if intent == "obligation":
        existing = flow.doc["obligations"].get(data["name"], {})
        independent = existing.get("review") and data["action"] == "satisfy"
        if data["action"] == "withdraw":
            grant = flow.definition.get("permissions", {}).get("withdraw", True)
            ensure(grant is True or grant and actor in grant, "withdraw", "withdrawal not authorized", "permission")
    pending = (approval_role or independent) and approval is None
    # Validate the same projected state on proposal and on review, inside the writer lock.
    draft = type(flow)(plain(flow.doc), flow.hooks) if pending else flow
    request = {"intent": intent, **data}
    name, before, after = apply(draft, intent, data, approval)
    draft.hooks.call("validate_change", draft.doc, change=request, participant=actor,
                     business_before=flow.business_before)
    if pending:
        proposal = {"kind": "review", "objective": f"审核 {intent} · {name}", "approval": request,
                    "materials": list(dict.fromkeys(data["basis"] + data.get("results", []))),
                    "inputs": {"change": request}, "requirements": [], "acceptance": after.get("acceptance", []),
                    "review": False, "submission": REVIEW}
        if approval_role:
            proposal["role"] = approval_role
        if independent:
            proposal["exclude"] = list({flow.results[r]["author"] for r in data["results"]})
        work = flow.create(proposal)
        work["baseline"] = baseline(flow)
        members = work["assignment"].get("participants")
        ensure(not members or set(members) - {actor} - set(proposal.get("exclude", [])),
               "by", "independent reviewer required")
        return {"pending": ticket(work)}
    if intent != "delivery":
        delivery.invalidate(flow, f"{intent}/{name} 已变更")
    flow.change = request
    ref = record(flow.doc, intent, name, before, after, data, approval)
    return {intent: after, "history_ref": ref}
