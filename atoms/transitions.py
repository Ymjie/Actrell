"""One transition graph can drive any number of independent JSON objects."""

from ..kernel.values import plain

name = "transitions"
version = "1.0"
description = "为每个对象独立维护状态，按同一张转换表发现、检查并执行操作。"
state_contract = "对象含 status 字段，可合并其他业务字段。rules 是 Python 字典 {当前状态: {事件: 目标状态或 (目标状态, 条件函数)}}。"
guarantees = "条件函数只接收传给 can 或 apply 的局部对象副本，返回布尔值。跨分区条件可用闭包读取外层状态。条件函数应只读，避免递归查询同一事件。执行时重新检查，只更新 status。转换表与函数保存在架构定义中。"
examples = [
    "rules = {'idle': {'start': 'busy'}, 'busy': {'stop': ('idle', lambda obj: obj['safe'])}}\nunit = {**transitions.new('idle'), 'safe': False}\ntransitions.apply(unit, rules, 'start')\nassert not transitions.can(unit, rules, 'stop')",
    "flow = {'draft': {'send': 'sent', 'drop': 'void'}}\nitem = transitions.new('draft')\nassert transitions.allowed(item, flow) == ['send', 'drop']",
]


def new(initial: str) -> dict:
    """返回含初始 status 的独立对象。"""
    if not isinstance(initial, str) or not initial.strip():
        raise ValueError("expected a nonempty status")
    return {"status": initial}


def _target(state, rules, event):
    edges = rules.get(state["status"], {})
    if event not in edges:
        return None
    target = edges[event]
    if isinstance(target, tuple):
        target, guard = target
        result = guard(plain(state))
        if type(result) is not bool:
            raise ValueError("transition guard must return a boolean")
        if not result:
            return None
    if not isinstance(target, str) or not target.strip():
        raise ValueError("expected a nonempty target status")
    return target


def can(state: dict, rules: dict, event: str) -> bool:
    """判断当前对象可否执行指定事件。"""
    return _target(state, rules, event) is not None


def allowed(state: dict, rules: dict) -> list[str]:
    """按转换表顺序列出当前允许的事件名。"""
    return [event for event in rules.get(state["status"], {}) if can(state, rules, event)]


def apply(state: dict, rules: dict, event: str) -> str:
    """校验并更新 status，返回目标状态。禁止的转换抛出 ValueError。"""
    target = _target(state, rules, event)
    if target is None:
        raise ValueError(f"cannot {event} from {state['status']}")
    state["status"] = target
    return target
