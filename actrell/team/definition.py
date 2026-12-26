"""The extraction contract is itself expressed with ordinary Actrell fields."""

from ..kernel.contracts import contract, parse
from ..kernel.errors import InvalidRequest

TEXT = {"type": "string", "minLength": 1}
NAMES = {"type": "array", "items": TEXT}
FLAG = {"type": "boolean", "default": False}
FIELDS = {"type": "object", "default": {}}
ROLE = {
    "duties": TEXT,
    "affiliation": {**TEXT, "required": False},
    "mutable": {**NAMES, "required": False},
    "kinds": {**NAMES, "required": False},
    "participants": {"anyOf": [TEXT, NAMES], "required": False},
    "materials": {**NAMES, "required": False},
    "submission": FIELDS,
    "requirements": {**NAMES, "default": []},
}
KIND = {
    "role": {**TEXT, "required": False}, "submission": FIELDS,
    "requirements": {**NAMES, "default": []}, "acceptance": {**NAMES, "default": []},
    "review": FLAG, "distinct": FLAG, "reviewer": {**TEXT, "required": False},
    "key": {**TEXT, "required": False},
    "replace": FLAG,
    "bind": {"type": "object", "additionalProperties": TEXT, "default": {}},
}
COVERAGE = {"kind": TEXT, "field": TEXT, "input": TEXT}
EXTRACTION = contract({
    "business": FIELDS,
    "permissions": {"type": "object", "default": {}, "additionalProperties": {
        "anyOf": [{"type": "boolean"}, {**NAMES, "minItems": 1}]}},
    "approvals": {"type": "object", "default": {}, "additionalProperties": TEXT},
    "roles": {"type": "object", "additionalProperties": {"type": "object", "fields": ROLE}, "default": {}},
    "dynamic_roles": FLAG, "open": FLAG,
    "revoke_claims": FLAG,
    "ceiling": {"type": "integer", "minimum": 1, "required": False},
    "limits": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 1},
               "default": {}},
    "parallel": {"anyOf": [{"type": "integer", "minimum": 1}, TEXT], "required": False},
    "kinds": {"type": "object", "default": {}, "additionalProperties": {"type": "object", "fields": KIND}},
    "completion": {"type": "object", "default": {}, "fields": {
        "final": {**TEXT, "required": False},
        "exclusive": FLAG,
        "optional": {**NAMES, "required": False},
        "requires": {**NAMES, "default": []},
        "covers": {"type": "array", "items": {"type": "object", "fields": COVERAGE}, "required": False},
        "references": {**NAMES, "required": False}}},
})


def ensure(ok, path, message, category=None, **details):
    if not ok:
        raise InvalidRequest(message, field=path, category=category, **details)


def check_role(name, role, inputs):
    ensure(name.strip() == name and name, "role", "expected a nonempty role name")
    ensure(set(role.get("mutable", [])) <= (set(ROLE) - {"mutable"}) | {"status"},
           "mutable", "unknown role attribute")
    role["submission"] = contract(role["submission"])
    members = role.get("participants")
    if isinstance(members, str):
        ensure(members in inputs, "participants", "unknown input binding")


def check_kind(name, kind, roles, inputs, business):
    path = "kinds." + name
    ensure(name.strip() == name and name and name != "review", path, "invalid or reserved kind")
    for key, action in (("role", name), ("reviewer", "review")):
        if key in kind:
            role = roles.get(kind[key])
            ensure(role is not None and action in role.get("kinds", [action]), path + "." + key,
                   "expected a declared role allowed to perform " + action)
    kind["submission"] = contract(kind["submission"])
    fields = contract(kind["submission"], roles.get(kind.get("role"), {}).get("submission"))
    for field, source in kind["bind"].items():
        location = f"{path}.bind.{field}"
        ensure(field in fields, location, "unknown submission field")
        if source in ("$participant", "$work"):
            source_type = "string"
        elif source in inputs:
            source_type = inputs[source].get("type")
        else:
            partition = source.removeprefix("business/")
            ensure(source.startswith("business/") and partition in business, location, "unknown binding")
            source_type = business[partition].get("type")
        target_type = fields[field].get("type")
        if source_type and target_type:
            ensure(source_type == target_type or (source_type, target_type) == ("integer", "number"),
                   location, "binding mismatch", code="binding.type", source=source_type, target=target_type)
    key = kind.get("key")
    ensure(not kind["replace"] or key, path + ".replace", "replacement requires key")
    if key and key != "$participant":
        spec = fields.get(key, {})
        ensure(spec.get("type") == "string" and spec.get("required"), path + ".key", "expected required string")


def check_approval(definition, intent, role):
    authors = definition["permissions"].get(intent)
    members = role.get("participants")
    if isinstance(authors, list) and isinstance(members, list) and "participants" not in role.get("mutable", []):
        ensure(any(author != reviewer for author in authors for reviewer in members), f"approvals.{intent}",
               "提议和独立审批需要不同参与者。仅限制操作者时使用 permissions。", code="approval.independence")


def configure(definition):
    ensure("finish" not in definition, "finish", "use team.completion", code="team.completion")
    definition["team"] = extract(definition["team"], definition["inputs"])


def extract(data, inputs):
    ensure(isinstance(data, dict), "definition", "expected a definition object")
    definition = parse(EXTRACTION, data)
    if not definition["kinds"] and "open" not in data:
        definition["open"] = True
    ensure(definition["kinds"] or definition["open"], "open", "closed definition without work types")
    limit = definition.get("parallel")
    if isinstance(limit, str):
        ensure(limit in inputs and inputs[limit].get("type", "integer") == "integer",
               "parallel", "expected an integer input binding")
    roles = definition["roles"]
    for name, role in roles.items():
        check_role(name, role, inputs)
    definition["business"] = contract(definition["business"])
    intents = {"business", "decision", "role", "work_type", "resource", "obligation", "delivery"}
    grants = intents | {"withdraw"}
    unknown = sorted(set(definition["permissions"]) - grants)
    ensure(not unknown, "permissions", "unknown permission", code="permission.unknown",
           allowed=sorted(grants), unknown=unknown)
    ensure(set(definition["approvals"]) <= intents, "approvals", "unknown approval")
    for intent, reviewer in definition["approvals"].items():
        ensure(reviewer in roles and "review" in roles[reviewer].get("kinds", ["review"]),
               "approvals", "expected a declared role allowed to review")
        check_approval(definition, intent, roles[reviewer])
    kinds = definition["kinds"]
    for name, kind in kinds.items():
        check_kind(name, kind, roles, inputs, definition["business"])
    end = definition["completion"]
    final = end.get("final")
    if final:
        ensure("delivery" not in definition["approvals"], "approvals.delivery", "incompatible with fixed delivery")
    else:
        ensure(definition["permissions"].get("delivery", True), "permissions.delivery", "no delivery path")
    for name in end.get("optional", []):
        ensure(name != final and name != "review" and name not in end["requires"] and
               all(entry["kind"] != name for entry in end.get("covers", [])),
               "completion.optional", "conflicts with a mandatory type")
    ensure(final is None or final in kinds, "completion.final", "undeclared final type")
    for name in end["requires"]:
        ensure(name in kinds and name != final, "completion.requires", "expected a preceding kind")
    lists = [key for key, spec in inputs.items() if spec.get("type") == "array"]
    end.setdefault("covers", [])
    for item in end["covers"]:
        name = item["kind"]
        ensure(name in kinds and name != final and item["field"] in kinds[name]["submission"] and
               item["input"] in lists, "completion.covers", "unknown kind, submission field or input")
    if final is None:
        ensure(not end["exclusive"], "completion.exclusive", "requires a fixed final kind")
        ensure(not end.get("references"), "completion.references", "open delivery takes results directly")
        return definition
    fields = kinds[final]["submission"]
    for name in end.setdefault("references", []):
        spec = fields.setdefault(name, {"type": "array", "items": {"type": "reference"},
                                        "required": True, "minItems": 1})
        ensure(spec.get("type") == "array" and spec.get("items", {}).get("type") == "reference"
               and spec["required"] and spec.get("maxItems", 1) >= 1 and name not in kinds[final]["bind"],
               f"kinds.{final}.submission.{name}", "expected nonempty reference array", code="final.references")
        spec["minItems"] = max(1, spec.get("minItems", 1))
    contract(fields, roles.get(kinds[final].get("role"), {}).get("submission"))
    return definition
