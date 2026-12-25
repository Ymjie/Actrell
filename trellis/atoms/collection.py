"""Identity-keyed input with a roster or an open threshold and explicit sealing."""

from collections.abc import Callable, Iterable
from typing import Any

from ..kernel.values import plain

name = "collection"
version = "1.0"
description = "按标识收集输入，检查名单、数量和附加条件，满足条件后封存。"
state_contract = "members 为名单或 None，minimum 为门槛，replace 控制覆盖，entries 按标识保存输入，sealed 标记封存。"
guarantees = "每个标识只计一次。封存时重新检查门槛和传入的条件，之后禁止写入。内容可见范围由架构控制。"
examples = [
    "bids = collection.new(['A', 'B'], replace=True)\ncollection.put(bids, 'A', 20)\ncollection.put(bids, 'A', 15)\ncollection.put(bids, 'B', 18)\nprices = collection.seal(bids)",
    "data = collection.new(minimum=2)\ncollection.put(data, 'sensor1', 5)\ncollection.put(data, 'sensor2', 8)\ncollection.seal(data, lambda entries: sum(entries.values()) > 10)",
]


def _identity(key):
    if not isinstance(key, str) or not key.strip():
        raise ValueError("expected a nonempty key")
    return key


def new(members: Iterable[str] | None = None, *, minimum: int | None = None, replace: bool = False) -> dict:
    """指定名单默认要求全部到齐。省略名单时开放加入，默认至少一项。"""
    if members is not None:
        if isinstance(members, str):
            raise ValueError("expected a roster of keys")
        members = [_identity(key) for key in members]
        if not members or len(set(members)) != len(members):
            raise ValueError("expected distinct members")
    if minimum is None:
        minimum = len(members) if members else 1
    if type(minimum) is not int or minimum < 1 or (members and minimum > len(members)):
        raise ValueError("unreachable or invalid minimum")
    if type(replace) is not bool:
        raise ValueError("expected a boolean replace flag")
    return {"members": members, "minimum": minimum, "replace": replace, "entries": {}, "sealed": False}


def put(state: dict, key: str, value: Any) -> int:
    """登记一个 JSON 值，返回已收集的不同标识数。"""
    _identity(key)
    if state["sealed"]:
        raise ValueError("collection is sealed")
    if state["members"] is not None and key not in state["members"]:
        raise ValueError(f"unknown member: {key}")
    entries = state["entries"]
    if key in entries and not state["replace"]:
        raise ValueError(f"duplicate submission: {key}")
    entries[key] = plain(value)
    return len(entries)


def entries(state: dict) -> dict:
    """返回当前全部输入的副本，包括未封存的内容。"""
    return plain(state["entries"])


def missing(state: dict) -> list[str]:
    """按名单顺序返回未提交者。开放加入时返回空列表。"""
    return [key for key in state["members"] or () if key not in state["entries"]]


def ready(state: dict, condition: Callable[[dict], bool] | None = None) -> bool:
    """数量达标后检查 condition(输入副本)。封存时传入相同条件。"""
    if len(state["entries"]) < state["minimum"]:
        return False
    if condition is None:
        return True
    result = condition(entries(state))
    if type(result) is not bool:
        raise ValueError("collection condition must return a boolean")
    return result


def progress(state: dict) -> dict:
    """返回 count、minimum、missing 和 sealed，省略输入内容。"""
    return {"count": len(state["entries"]), "minimum": state["minimum"],
            "missing": missing(state), "sealed": state["sealed"]}


def seal(state: dict, condition: Callable[[dict], bool] | None = None) -> dict:
    """检查条件并封存一次，返回按标识组织的输入副本。"""
    if state["sealed"] or not ready(state, condition):
        raise ValueError("collection is sealed or incomplete")
    state["sealed"] = True
    return entries(state)
