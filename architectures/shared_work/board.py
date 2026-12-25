"""Board transitions and their append-only record."""

from ... import action
from ..results import active
from ..results import text as nonempty


def pending(state):
    return [key for key, item in state["items"].items() if item["status"] in ("claimed", "disputed")]


def has_item(status):
    def available(state):
        return active(state) and any(item["status"] == status for item in state["items"].values())

    return available


def event(state, kind, **details):
    row = {"event": kind, **details}
    state["events"].append(row)
    return row


def create(state, kind, content, author, status):
    key = f"B{len(state['items']) + 1}"
    item = {"item_id": key, "text": nonempty(content), "author": author, "status": status, "kind": kind}
    state["items"][key] = item
    event(state, kind, item_id=key, text=item["text"], author=author)
    return item


def require_item(state, item_id, status):
    item = state["items"].get(item_id)
    if not item or item["status"] != status:
        raise ValueError(f"item {item_id} must be {status}")
    return item


@action(group="工作板", read_only=True)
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


@action(group="工作板", available=has_item("open"))
def claim(state, item_id: str, owner: str | None = None):
    """认领开放事项，可记录负责人。"""
    item = require_item(state, item_id, "open")
    item.update(status="claimed", owner=nonempty(owner) if owner is not None else None)
    event(state, "claim", item_id=item_id, owner=item["owner"])
    return item


@action(group="工作板", available=has_item("claimed"))
def release(state, item_id: str, reason: str = ""):
    """释放已认领事项，保留认领历史。"""
    item = require_item(state, item_id, "claimed")
    item.update(status="open", owner=None)
    event(state, "release", item_id=item_id, reason=reason)
    return item


@action(group="工作板", available=has_item("claimed"))
def done(state, item_id: str, result: str):
    """登记已认领事项的结果。"""
    item = require_item(state, item_id, "claimed")
    item.update(status="done", result=nonempty(result))
    event(state, "done", item_id=item_id, result=item["result"])
    return item


@action(group="讨论", available=active)
def note(state, text: str, author: str | None = None):
    """追加一条共享说明。"""
    return event(state, "note", text=nonempty(text), author=author)


@action(group="讨论", available=active)
def challenge(state, text: str, author: str | None = None):
    """提出需要裁决的异议。"""
    return create(state, "challenge", text, author, "disputed")


@action(group="讨论", available=has_item("disputed"))
def resolve(state, item_id: str, resolution: str, author: str | None = None):
    """解决异议并记录裁决。"""
    item = require_item(state, item_id, "disputed")
    item.update(status="resolved", resolution=nonempty(resolution))
    event(state, "resolve", item_id=item_id, resolution=item["resolution"], author=author)
    return item
