"""The extraction contract is itself expressed with ordinary Actrell fields."""

import re

from .contracts import contract, parse
from .errors import InvalidRequest
from .values import canonical, decode, plain

TEXT = {"type": "string", "minLength": 1}
NAMES = {"type": "array", "items": TEXT}
FLAG = {"type": "boolean", "default": False}
FIELDS = {"type": "object", "default": {}, "description": "字段名 → Contract 字段规格，默认必填"}
ROLE = {
    "duties": TEXT,
    "kinds": {**NAMES, "required": False, "description": "允许执行的类型，省略为不限，独立复核类型为 review"},
    "participants": {"anyOf": [TEXT, NAMES], "required": False, "description": "输入数组的字段名，或成员姓名数组"},
    "materials": {**NAMES, "required": False, "description": "允许引用的成果类型"},
    "submission": FIELDS,
    "requirements": {**NAMES, "default": []},
}
KIND = {
    "role": {**TEXT, "required": False}, "submission": FIELDS,
    "requirements": {**NAMES, "default": []}, "acceptance": {**NAMES, "default": []},
    "review": FLAG, "reviewer": {**TEXT, "required": False},
    "key": {**TEXT, "required": False, "description": "$participant 或必填字符串提交字段，按此唯一"},
    "replace": FLAG,
    "bind": {"type": "object", "additionalProperties": TEXT, "default": {},
             "description": "提交字段 → 输入字段名、$participant 或 $work"},
}
COVERAGE = {"kind": TEXT, "field": TEXT, "input": TEXT}
EXTRACTION = contract({
    "goal": TEXT,
    "basis": {**NAMES, "minItems": 1, "description": "逐字摘录关键依据，每项是原文子串"},
    "rules": {**NAMES, "minItems": 1, "description": "含语义判断的协作与验收规则"},
    "inputs": FIELDS,
    "roles": {"type": "object", "additionalProperties": {"type": "object", "fields": ROLE}, "default": {}},
    "dynamic_roles": FLAG, "open": {**FLAG, "description": "允许自创工作类型"},
    "parallel": {"anyOf": [{"type": "integer", "minimum": 1}, TEXT], "required": False,
                 "description": "并行上限或输入字段名，省略为不限"},
    "kinds": {"type": "object", "additionalProperties": {"type": "object", "fields": KIND},
              "description": "工作类型名 → 规格。review 由内核生成，禁止在此声明。materials 权限属于角色。"},
    "completion": {"type": "object", "fields": {
        "final": {**TEXT, "description": "最终交付的工作类型"},
        "requires": {**NAMES, "default": [], "description": "各需至少一份已采纳成果的前置工作类型"},
        "covers": {"type": "array", "items": {"type": "object", "fields": COVERAGE}, "default": [],
                   "description": "已采纳的 kind 成果中 field 的值须逐项覆盖 input 数组"}}},
    "gaps": {**NAMES, "default": [], "description": "无法落实的强制规则，非空时阻止登记"},
})


def ensure(ok, path, message):
    if not ok:
        raise InvalidRequest(message, field=path)


def check_role(name, role, inputs):
    ensure(name.strip() == name and name, "role", "expected a nonempty role name")
    role["submission"] = contract(role["submission"])
    members = role.get("participants")
    if isinstance(members, str):
        ensure(members in inputs, "participants", "unknown input binding")


def fixed_fields(original):
    """Optional literal fragments give Markdown authors control over exact bindings."""
    original = original.replace("\r\n", "\n")
    fences = list(re.finditer(r"^```actrell[ \t]*$", original, re.M))
    if not fences:
        return {}
    ensure(len(fences) == 1, "fixed", "use one actrell block per architecture")
    body = original[fences[0].end():]
    end = re.search(r"^```[ \t]*$", body, re.M)
    ensure(end, "fixed", "close the actrell block")
    try:
        fields = decode(body[:end.start()])
    except ValueError as error:
        raise InvalidRequest(str(error), field="fixed") from error
    ensure(isinstance(fields, dict), "fixed", "expected a definition fragment")
    return fields


def merge_fixed(data, fixed, prefix=""):
    for key, value in fixed.items():
        path = prefix + key
        if key not in data:
            data[key] = value
        elif isinstance(value, dict) and isinstance(data[key], dict):
            merge_fixed(data[key], value, path + ".")
        else:
            ensure(canonical(data[key]) == canonical(value), path, "conflict with Markdown fixed value, omit this field")


def extract(original, data):
    ensure(isinstance(data, dict), "definition", "expected a definition object")
    data = plain(data)
    merge_fixed(data, fixed_fields(original))
    definition = parse(EXTRACTION, data)
    ensure(not definition["gaps"], "gaps", "；".join(definition["gaps"]))
    for index, quote in enumerate(definition["basis"]):
        ensure(quote.strip() and quote in original, f"basis[{index}]", "quote the exact Markdown source")
    inputs = definition["inputs"] = contract(definition["inputs"])
    limit = definition.get("parallel")
    if isinstance(limit, str):
        ensure(limit in inputs, "parallel", "unknown input binding")
    roles = definition["roles"]
    for name, role in roles.items():
        check_role(name, role, inputs)
    kinds = definition["kinds"]
    for name, kind in kinds.items():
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
            ensure(field in fields and (source in inputs or source in ("$participant", "$work")),
                   path + ".bind", "unknown binding")
        key = kind.get("key")
        ensure(not kind["replace"] or key, path + ".replace", "replacement requires key")
        if key and key != "$participant":
            spec = fields.get(key, {})
            ensure(spec.get("type") == "string" and spec.get("required"), path + ".key", "expected required string")
    end = definition["completion"]
    final = end["final"]
    ensure(final in kinds, "completion.final", "declare final in kinds")
    for name in end["requires"]:
        ensure(name in kinds and name != final, "completion.requires", "expected a preceding kind")
    for item in end["covers"]:
        name = item["kind"]
        ensure(name in kinds and name != final and item["field"] in kinds[name]["submission"] and
               item["input"] in inputs, "completion.covers", "unknown kind, submission field or input")
    return definition
