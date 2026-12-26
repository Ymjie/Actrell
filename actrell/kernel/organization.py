"""Organization changes affect future assignments, never rewrite frozen work."""

from . import capabilities as rules
from .contracts import contract, parse, validate
from .definition import KIND, ROLE, TEXT, check_kind, check_role, ensure
from .ledger import ACTIVE
from .values import canonical

STATUS = {"enum": ["active", "paused", "retired"], "required": False}
ROLE_FIELDS = {key: {**spec, "required": False} for key, spec in ROLE.items() if key != "mutable"}
TYPE_FIELDS = {key: {**spec, "required": False} for key, spec in KIND.items()}
for field in (*ROLE_FIELDS.values(), *TYPE_FIELDS.values()):
    field.pop("default", None)

SCHEMAS = {
    "role": {"name": TEXT, **ROLE_FIELDS, "status": STATUS},
    "work_type": {"name": TEXT, **TYPE_FIELDS, "status": STATUS},
    "resource": {"name": {**TEXT, "default": "*"},
                 "limit": {"anyOf": [{"type": "integer", "minimum": 1}, {"type": "null"}]}, "reason": TEXT},
}


def bindings(kind, role, inputs, name="work_type"):
    for field, source in kind["bind"].items():
        if source in ("$participant", "$work") or source.startswith("business/") and source not in inputs:
            continue
        path = f"kinds.{name}.bind.{field}"
        ensure(source in inputs, path, "missing bound input", code="binding.input", source=source)
        spec = kind["submission"].get(field, role.get("submission", {}).get(field))
        validate(inputs[source], spec, path, lambda _: False)


def update_role(flow, data, before):
    name = data["name"]
    declared = flow.definition["roles"].get(name)
    ensure(declared or flow.definition["dynamic_roles"], "role", "dynamic roles disabled")
    values = dict(before or {})
    for key in (*ROLE_FIELDS, "status"):
        if key in data:
            if declared and key not in declared.get("mutable", []):
                ensure(canonical(values.get(key)) == canonical(data[key]), key, "fixed role attribute")
            values[key] = data[key]
    ensure(values.get("duties"), "duties", "required", code="field.required")
    values.setdefault("requirements", [])
    values.setdefault("submission", {})
    if declared:
        values["submission"] = contract(declared["submission"], values["submission"])
        values["requirements"] = list(dict.fromkeys(declared["requirements"] + values["requirements"]))
    check_role(name, values, flow.doc["inputs"])
    rules.members(values, flow.doc["inputs"])
    for kind, spec in {**flow.definition["kinds"], **flow.doc["work_types"]}.items():
        if spec.get("status") == "retired":
            continue
        if spec.get("role") == name:
            fields = contract(spec["submission"], values["submission"])
            ensure(set(spec["bind"]) <= fields.keys(), "submission", "binding required by " + kind)
            if spec.get("key") not in (None, "$participant"):
                field = fields.get(spec["key"], {})
                ensure(field.get("type") == "string" and field.get("required"), "submission", "key required by " + kind)
            ensure(kind in values.get("kinds", [kind]), "kinds", "required by " + kind)
    return values


def update_type(flow, data, before):
    name = data["name"]
    base = flow.definition["kinds"].get(name)
    ensure(flow.definition["open"] or base, "name", "undeclared type")
    values = {k: v for k, v in (before or {}).items() if k in KIND}
    values.update({k: v for k, v in data.items() if k in KIND})
    if base:
        for key in ("role", "reviewer", "key", "replace", "bind"):
            if key in base:
                ensure(values.setdefault(key, base[key]) == base[key], key, "fixed by architecture")
        for key in ("requirements", "acceptance"):
            values[key] = list(dict.fromkeys(base[key] + values.get(key, [])))
        values["submission"] = contract(base["submission"], values.get("submission"))
        values["review"] = base["review"] or values.get("review", False)
    spec = parse(contract(KIND), values)
    business = dict(flow.definition.get("business", {}))
    business.update({key: row["schema"] for key, row in flow.doc["business"].items()})
    check_kind(name, spec, flow.roles, flow.definition["inputs"], business)
    bindings(spec, flow.roles.get(spec.get("role"), {}), flow.doc["inputs"])
    if name in flow.state["current"] or any(w["kind"] == name for w in flow.works.values()):
        old = before or base or {}
        ensure(old.get("key") == spec.get("key") and old.get("replace", False) == spec["replace"],
               "key", "cannot change identity or replacement rules for existing records")
    return spec


def update(flow, intent, data, before):
    name = data["name"]
    if intent == "resource":
        limit = data["limit"]
        ceiling = flow.definition.get("ceiling")
        if name == "*":
            ensure(ceiling is None or limit is not None and limit <= ceiling, "limit", "exceeds ceiling")
            flow.doc["parallel"] = limit
        return {"limit": limit}
    ensure(not before or before.get("status") != "retired", "status", "record retired")
    row = update_role(flow, data, before) if intent == "role" else update_type(flow, data, before)
    row["status"] = data.get("status", (before or {}).get("status", "active"))
    return row


def refresh(flow, intent, row):
    if intent not in ("role", "work_type"):
        return
    for work in list(flow.works.values()):
        if work["status"] not in ACTIVE or work["status"] == "review":
            continue
        key = "role" if intent == "role" else "kind"
        if work.get(key) != row["name"]:
            continue
        if work.get("issued"):
            if intent == "role" and flow.definition.get("revoke_claims"):
                flow.ledger.move(work, "cancelled")
                if "target" in work:
                    flow.ledger.move(flow.works[flow.results[work["target"]]["work_id"]], "rejected")
            continue
        flow.prepare(work)
    callback = "validate_role" if intent == "role" else "validate_work_type"
    flow.hooks.call(callback, flow.doc, **{intent: row})


def available(flow, work):
    role = flow.roles.get(work.get("role"), {})
    spec = flow.doc["work_types"].get(work["kind"], {})
    if any(row.get("status", "active") != "active" for row in (role, spec)):
        return False
    limit = flow.doc["resources"].get(work["kind"], {}).get("limit")
    if limit is None:
        return True
    busy = sum(w["kind"] == work["kind"] and w["status"] in ("running", "blocked") for w in flow.works.values())
    return busy < limit
