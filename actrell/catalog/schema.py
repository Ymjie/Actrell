"""Common, intentionally sparse architecture definition."""

from ..kernel.contracts import contract, parse, validate
from ..kernel.errors import InvalidRequest
from ..kernel.values import canonical

TEXT = {"type": "string", "minLength": 1}
STRINGS = {"type": "array", "items": TEXT, "default": []}
OBJECT = {"type": "object", "required": False}
RESERVED = {"record", "finish", "retry"}
INTELLIGENCE = {"type": "object", "required": False, "additionalProperties": {
    "type": "object", "fields": {
        "purpose": TEXT, "context": {"required": False},
        "guidance": {"type": "array", "items": TEXT, "required": False},
        "independent": {"type": "boolean", "required": False},
        "references": {"type": "boolean", "required": False},
    },
}}
TRANSITION = {"type": "object", "fields": {
    "to": TEXT,
    "fields": {"type": "object", "default": {}},
}}
PHASE = {"type": "object", "fields": {
    "actions": {"type": "object", "additionalProperties": TRANSITION, "default": {}},
    "can_finish": {"type": "boolean", "default": False},
}}
FLOW = {"type": "object", "required": False, "fields": {
    "initial": TEXT,
    "states": {"type": "object", "additionalProperties": PHASE},
}}
SYSTEM_ACTIONS = {"@join", "@claim", "@release", "@transfer"}
PARTICIPATION = {"type": "array", "minItems": 1, "required": False, "items": {
    "type": "object", "fields": {
        "actions": {"type": "array", "items": TEXT, "minItems": 1, "uniqueItems": True},
        "level": {"enum": ["local", "verified"]},
        "task": {**TEXT, "required": False},
        "release_by": {**TEXT, "required": False},
        "different_from": {**TEXT, "required": False},
    },
}}
EXTRACTION = contract({
    "participation": PARTICIPATION,
    "goal": TEXT, "rules": STRINGS, "basis": STRINGS, "gaps": STRINGS,
    "inputs": {"type": "object", "default": {}},
    "records": {"type": "boolean", "default": True}, "settings": OBJECT,
    "flow": FLOW, "finish": OBJECT, "intelligence": INTELLIGENCE,
})


def check_intelligence(items, available):
    for name, item in items.items():
        path = f"intelligence.{name}"
        if not name.strip() or name == "retry" or (available is not None and name not in available):
            raise InvalidRequest("expected an available action", field=path)
        if not item["purpose"].strip():
            raise InvalidRequest("expected a business question", field=path + ".purpose")


def dynamic_intelligence(items, operations):
    parsed = validate(items, EXTRACTION["intelligence"], "intelligence")
    check_intelligence(parsed, operations)
    return parsed


def extract(original, data, *, has_code=False):
    definition = parse(EXTRACTION, data)
    if not definition["goal"].strip():
        raise InvalidRequest("empty goal", field="goal", code="definition.goal")
    if definition["gaps"]:
        raise InvalidRequest("unresolved requirements", field="gaps", code="definition.gaps", gaps=definition["gaps"])
    for index, quote in enumerate(definition["basis"]):
        if not quote.strip() or quote not in original:
            raise InvalidRequest("unknown source excerpt", field=f"basis[{index}]", code="definition.basis")
    definition["inputs"] = contract(definition["inputs"])
    if "flow" in definition:
        validate_flow(definition["flow"])
    if "finish" in definition:
        definition["finish"] = finish_contract(definition)
    available = {"finish"}
    if definition["records"]:
        available.add("record")
    if "flow" in definition:
        for phase in definition["flow"]["states"].values():
            available.update(phase["actions"])
    elif has_code:
        available = None  # The extension owns its dynamic menu.
    check_intelligence(definition.get("intelligence", {}), available)
    if "participation" in definition:
        check_participation(definition["participation"], available)
    return definition


def check_participation(rules, available):
    if available and SYSTEM_ACTIONS.intersection(available):
        raise InvalidRequest("参与者系统操作名已保留", field="participation")
    policies = {}
    tasks = set()
    for rule in rules:
        if "task" in rule:
            if not rule["task"].strip() or rule["task"] in tasks:
                raise InvalidRequest("同一任务的操作应合并到同一规则", field="participation.task")
            tasks.add(rule["task"])
        for name in rule["actions"]:
            if (not name.strip() or name == "retry" or name in SYSTEM_ACTIONS or name in policies
                    or (available is not None and name not in available)):
                raise InvalidRequest("请指定可用且只受一条规则约束的操作", field="participation.actions", action=name)
            policies[name] = rule
    for name, rule in policies.items():
        release = rule.get("release_by")
        if release and ("task" not in rule or release not in policies or
                        (rule["level"] == "verified" and policies[release]["level"] != "verified")):
            raise InvalidRequest("解除领取需要指定同级或更高等级的署名操作", field="participation.release_by")
        source = rule.get("different_from")
        if source and (source == name or rule["level"] != "verified" or policies.get(source, {}).get("level") != "verified"):
            raise InvalidRequest("异人核验需要两个不同的 verified 操作", field="participation.different_from")


def finish_contract(definition):
    fields = definition["finish"]
    manual = {key: spec for key, spec in fields.items() if not isinstance(spec, dict) or "from" not in spec}
    checked = contract(manual)
    states = definition.get("flow", {}).get("states", {})
    for name, field in fields.items():
        if name in manual:
            continue
        source = field["from"]
        path = "finish." + name + ".from"
        if not name.strip() or set(field) != {"from"} or not isinstance(source, dict) or not all(
                isinstance(item, str) for item in source.values()):
            raise InvalidRequest("expected an exclusive field source", field=path)
        if set(source) == {"input"} and source["input"] in definition["inputs"]:
            checked[name] = field
        elif set(source) == {"action", "field"}:
            specs = [state["actions"][source["action"]]["fields"].get(source["field"])
                     for state in states.values() if source["action"] in state["actions"]]
            if not specs or None in specs or len({canonical(spec) for spec in specs}) != 1:
                raise InvalidRequest("引用的操作字段缺失或跨阶段规格不一致", field=path)
            checked[name] = field
        else:
            raise InvalidRequest("请引用已声明的 input 或 action 和 field", field=path)
    return checked


def flow_diagnostics(definition):
    """Report structural dead ends without deciding whether a flow should end."""
    if not definition or "flow" not in definition:
        return []
    states = definition["flow"]["states"]
    reverse = {name: [] for name in states}
    pending = []
    for name, state in states.items():
        if state["can_finish"]:
            pending.append(name)
        for action, step in state["actions"].items():
            reverse[step["to"]].append((name, action))
    reachable = set(pending)
    while pending:
        for source, _ in reverse[pending.pop()]:
            if source not in reachable:
                reachable.add(source)
                pending.append(source)
    blocked = sorted(states.keys() - reachable)
    if not blocked:
        return []
    entries = [{"from": source, "action": action, "to": target} for target in blocked
               for source, action in reverse[target] if source in reachable]
    return [{"code": "flow.no_finish_path", "states": blocked, "entries": entries,
             "hint": "这些状态无法到达封存阶段，请核对是否需要持续运行或增加返回路径。"}]


def capabilities(definition):
    states = definition.get("flow", {}).get("states", {})
    actions = {action for state in states.values() for action in state["actions"]}
    actions.update(definition.get("intelligence", {}))
    for rule in definition.get("participation", []):
        actions.update(rule["actions"])
    return {"required_inputs": [key for key, field in definition["inputs"].items() if field["required"]],
            "operations": sorted(actions)}


def validate_flow(flow):
    states = flow["states"]
    if flow["initial"] not in states:
        raise InvalidRequest("unknown initial state", field="flow.initial")
    for name, phase in states.items():
        path = f"flow.states.{name}"
        if not name.strip():
            raise InvalidRequest("empty state name", field="flow.states")
        if not phase["actions"] and not phase["can_finish"]:
            raise InvalidRequest("state needs an action or can_finish", field=path)
        for action, step in phase["actions"].items():
            location = f"{path}.actions.{action}"
            if not action.strip() or action in RESERVED:
                raise InvalidRequest("empty or reserved action", field=location)
            if step["to"] not in states:
                raise InvalidRequest("unknown target state", field=location + ".to")
            step["fields"] = contract(step["fields"], prefix=location + ".fields.")

    pending = [flow["initial"]]
    reached = set()
    while pending:
        name = pending.pop()
        if name not in reached:
            reached.add(name)
            pending.extend(step["to"] for step in states[name]["actions"].values())
    if len(reached) != len(states):
        raise InvalidRequest("unreachable states", field="flow.states", unreachable=sorted(states.keys() - reached))
