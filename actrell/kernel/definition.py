"""The extraction contract is itself expressed with ordinary Actrell fields."""

from .contracts import contract, parse
from .errors import InvalidRequest

GUIDANCE = (
    "按原文提取可复用定义，必填 goal、basis 原文逐字子串数组和 rules 字符串数组。只把当前具体值放入启动输入。"
    "原文未指定的角色、工作类型和交付形式留到实例运行时决定，省略 roles、kinds、completion。"
    "开放探索用 open=true，允许增设角色用 dynamic_roles=true。只在原文明令限定角色能力时填写角色的 kinds。"
    "固定交付才设 completion.final。按原文选择 capabilities，核对可选场景和授权。无法执行的硬性要求列入 gaps。"
    "默认按人填写字段，选择或计算的值必须可填写。仅复制已知原值时用 bind。"
)

TEXT = {"type": "string", "minLength": 1}
NAMES = {"type": "array", "items": TEXT}
FLAG = {"type": "boolean", "default": False}
FIELDS = {"type": "object", "default": {}, "description": "字段名 → 规格，默认必填。type 用 string/integer/number/boolean/array/object/reference。数组用 items，对象用 fields 或 additionalProperties。"}
ROLE = {
    "duties": TEXT,
    "affiliation": {**TEXT, "required": False},
    "mutable": {**NAMES, "required": False, "description": "预置角色允许修改的属性，含 status"},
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
             "description": "自动填入并隐藏提交字段，来源为输入名、business/分区名、$participant 或 $work。人工选值和统计省略 bind"},
}
COVERAGE = {"kind": TEXT, "field": TEXT, "input": TEXT}
EXTRACTION = contract({
    "goal": TEXT,
    "basis": {**NAMES, "minItems": 1, "description": "逐字摘录关键依据，每项是原文子串"},
    "rules": {**NAMES, "minItems": 1, "description": "含语义判断的协作与验收规则"},
    "inputs": FIELDS,
    "business": {**FIELDS, "description": "业务分区名到值规格，可声明 default 初值"},
    "permissions": {"type": "object", "default": {}, "additionalProperties": {
        "anyOf": [{"type": "boolean"}, {**NAMES, "minItems": 1}]},
        "description": "正式变更名 → 布尔授权或获准的操作者姓名数组"},
    "approvals": {"type": "object", "default": {}, "additionalProperties": TEXT,
                  "description": "需独立审批的正式变更名 → 审核角色名"},
    "roles": {"type": "object", "additionalProperties": {"type": "object", "fields": ROLE}, "default": {}},
    "dynamic_roles": FLAG, "open": {**FLAG, "description": "允许自创工作类型"},
    "revoke_claims": {**FLAG, "description": "角色修订时立即撤销旧领取，须重新安排"},
    "ceiling": {"type": "integer", "minimum": 1, "required": False},
    "limits": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 1},
               "default": {}, "description": "工作类型 → 初始并发上限"},
    "parallel": {"anyOf": [{"type": "integer", "minimum": 1}, TEXT], "required": False,
                 "description": "并行上限或输入字段名，省略为不限"},
    "kinds": {"type": "object", "default": {}, "additionalProperties": {"type": "object", "fields": KIND},
              "description": "工作类型名 → 规格。review 由内核生成，禁止在此声明。materials 权限属于角色。"},
    "completion": {"type": "object", "default": {}, "fields": {
        "final": {**TEXT, "required": False, "description": "仅固定交付时指定工作类型，开放交付省略"},
        "exclusive": {**FLAG, "description": "固定交付期间禁止追加工作"},
        "optional": {**NAMES, "required": False, "description": "允许在封存时结束的可选工作类型"},
        "requires": {**NAMES, "default": [], "description": "各需至少一份已采纳成果的前置工作类型"},
        "covers": {"type": "array", "items": {"type": "object", "fields": COVERAGE}, "required": False,
                   "description": "原文要求逐项覆盖时，前置 kind 的 field 须覆盖 input 数组"},
        "references": {**NAMES, "required": False,
                       "description": "要求引用成果时列出最终交付的引用数组字段名，内核生成契约"}}},
    "gaps": {**NAMES, "default": [], "description": "无法落实的强制规则，非空时阻止登记"},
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
                   location, f"不能把 {source_type} 原值填入 {target_type}。需要人工选值或计算时移除该绑定")
    key = kind.get("key")
    ensure(not kind["replace"] or key, path + ".replace", "replacement requires key")
    if key and key != "$participant":
        spec = fields.get(key, {})
        ensure(spec.get("type") == "string" and spec.get("required"), path + ".key", "expected required string")


def extract(original, data):
    ensure(isinstance(data, dict), "definition", "expected a definition object")
    definition = parse(EXTRACTION, data)
    if not definition["kinds"] and "open" not in data:
        definition["open"] = True
    ensure(definition["kinds"] or definition["open"], "open", "allow creation or declare work types")
    ensure(not definition["gaps"], "gaps", "；".join(definition["gaps"]), "judgment")
    for index, quote in enumerate(definition["basis"]):
        ensure(quote.strip() and quote in original, f"basis[{index}]", "quote the exact Markdown source")
    inputs = definition["inputs"] = contract(definition["inputs"])
    limit = definition.get("parallel")
    if isinstance(limit, str):
        ensure(limit in inputs and inputs[limit].get("type", "integer") == "integer",
               "parallel", "expected an integer input binding")
    roles = definition["roles"]
    for name, role in roles.items():
        check_role(name, role, inputs)
    definition["business"] = contract(definition["business"])
    intents = {"business", "decision", "role", "work_type", "resource", "obligation", "delivery"}
    ensure(set(definition["permissions"]) <= intents | {"withdraw"}, "permissions", "unknown permission")
    ensure(set(definition["approvals"]) <= intents, "approvals", "unknown approval")
    for reviewer in definition["approvals"].values():
        ensure(reviewer in roles and "review" in roles[reviewer].get("kinds", ["review"]),
               "approvals", "expected a declared role allowed to review")
    kinds = definition["kinds"]
    for name, kind in kinds.items():
        check_kind(name, kind, roles, inputs, definition["business"])
    end = definition["completion"]
    final = end.get("final")
    if final:
        ensure("delivery" not in definition["approvals"], "approvals.delivery", "use review on the fixed final kind")
    else:
        ensure(definition["permissions"].get("delivery", True), "permissions.delivery", "no delivery path")
    for name in end.get("optional", []):
        ensure(name != final and name != "review" and name not in end["requires"] and
               all(entry["kind"] != name for entry in end.get("covers", [])),
               "completion.optional", "conflicts with a mandatory type")
    ensure(final is None or final in kinds, "completion.final", "declare final in kinds")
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
               f"kinds.{final}.submission.{name}", "引用必须是非空 reference 数组，省略该字段规格由内核生成")
        spec["minItems"] = max(1, spec.get("minItems", 1))
    contract(fields, roles.get(kinds[final].get("role"), {}).get("submission"))
    return definition
