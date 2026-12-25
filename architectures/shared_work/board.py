"""Board transitions and their append-only record."""

from ... import action
from ...atoms import transitions
from ..results import active
from .._values import text as nonempty

FLOW = {
    "open": {"claim": "claimed"},
    "claimed": {"release": "open", "done": "done"},
    "disputed": {"resolve": "resolved"},
}


def pending(state):
    return [key for key, item in state["items"].items() if item["status"] in ("claimed", "disputed")]


def eligible(state, operation):
    return (item for item in state["items"].values() if transitions.can(item, FLOW, operation))


def has_item(operation):
    def available(state):
        return active(state) and any(eligible(state, operation))

    return available


def example_for(operation, **params):
    def example(state):
        key = next(eligible(state, operation))["item_id"]
        return [{"item_id": key, **params}]

    return example


def event(state, kind, **details):
    row = {"event": kind, **details}
    state["events"].append(row)
    return row


def create(state, kind, content, author, status):
    key = f"B{len(state['items']) + 1}"
    item = {**transitions.new(status), "item_id": key, "text": nonempty(content), "author": author, "kind": kind}
    state["items"][key] = item
    event(state, kind, item_id=key, text=item["text"], author=author)
    return item


def move(state, item_id, operation):
    item = state["items"].get(item_id)
    if not item:
        raise ValueError(f"unknown item: {item_id}")
    transitions.apply(item, FLOW, operation)
    return item


@action(group="工作板", read_only=True, examples=lambda state: [{"since": len(state["events"])}])
def board(state, since: int = 0):
    """查看事项和指定游标之后的事件，cursor 可用于下次查询。"""
    events = state["events"]
    if not 0 <= since <= len(events):
        raise ValueError("invalid board cursor")
    return {"cursor": len(events), "events": events[since:], "items": state["items"]}


@action(group="工作板", available=active)
def offer(state, text: str, author: str | None = None):
    """提出可认领事项，未认领的建议可以留待后续。"""
    return create(state, "offer", text, author, "open")


@action(group="工作板", available=has_item("claim"), examples=example_for("claim", owner="实际负责人"))
def claim(state, item_id: str, owner: str | None = None):
    """认领开放事项，成功后开始执行。若已被认领，刷新 board 选择其他工作。"""
    item = move(state, item_id, "claim")
    item.update(owner=nonempty(owner) if owner is not None else None)
    event(state, "claim", item_id=item_id, owner=item["owner"])
    return item


@action(group="工作板", available=has_item("release"), examples=example_for("release", reason="交还原因"))
def release(state, item_id: str, reason: str = ""):
    """释放已认领事项，保留认领历史。"""
    item = move(state, item_id, "release")
    item.update(owner=None)
    event(state, "release", item_id=item_id, reason=reason)
    return item


@action(group="工作板", available=has_item("done"), examples=example_for("done", result="实际结果"))
def done(state, item_id: str, result: str):
    """登记已认领事项的结果。"""
    item = move(state, item_id, "done")
    item.update(result=nonempty(result))
    event(state, "done", item_id=item_id, result=item["result"])
    return item


@action(group="讨论", available=active)
def note(state, text: str, author: str | None = None):
    """追加一条共享说明。"""
    return event(state, "note", text=nonempty(text), author=author)


@action(group="讨论", available=active, examples=[{"text": "需要裁决的问题与依据", "author": "提出人"}])
def challenge(state, text: str, author: str | None = None):
    """提出需要裁决的异议。"""
    return create(state, "challenge", text, author, "disputed")


@action(group="讨论", available=has_item("resolve"), examples=example_for("resolve", resolution="裁决及依据"))
def resolve(state, item_id: str, resolution: str, author: str | None = None):
    """解决异议并记录裁决。"""
    item = move(state, item_id, "resolve")
    item.update(resolution=nonempty(resolution))
    event(state, "resolve", item_id=item_id, resolution=item["resolution"], author=author)
    return item
