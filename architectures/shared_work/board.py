"""工作板的可见事件和任务分配。"""

from ...kernel import action
from .lib.board import claimed, new_item, record, unfinished

TEAM = ("main", "member")


@action(group="工作板", roles=TEAM, mode="read")
def board(work, since: int | None = None):
    """读取当前工作板或游标之后的可见事件。"""
    state = work.state["board"]
    events = state["events"]
    start = since or 0
    if not 0 <= start <= len(events):
        raise ValueError("invalid board cursor")
    visible = [event for event in events[start:]
               if event.get("to") in (None, work.actor.id) or event["actor"] == work.actor.id]
    return work.response(result={
        "cursor": len(events), "events": visible, "items": state["items"] if since is None else {},
    })


@action(group="工作板", roles=TEAM)
def offer(work, text: str):
    """提出可领取的任务。"""
    return new_item(work, "offer", text)


@action(group="工作板", roles=TEAM)
def note(work, text: str):
    """记录共享说明。"""
    return record(work, "note", text=text)


@action(group="工作板", roles=TEAM)
def challenge(work, text: str):
    """提出需主会话裁决的质疑。"""
    return new_item(work, "challenge", text)


@action(group="工作板", roles=TEAM)
def message(work, to: str, text: str):
    """给指定成员留言。"""
    if to != "main":
        recipient = work.state["assignments"].get(to)
        if not recipient or recipient["status"] != "bound":
            raise ValueError("unknown or inactive recipient")
    return record(work, "message", to=to, text=text)


@action(group="工作板", roles=TEAM)
def claim(work, item: str):
    """认领开放任务。"""
    task = unfinished(work, item)
    if task["state"] != "open":
        raise ValueError("already claimed")
    task.update(state="claimed", owner=work.actor.id)
    return record(work, "claim", item=item)


@action(group="工作板", roles=TEAM)
def release(work, item: str, text: str):
    """释放已认领的任务并说明原因。"""
    claimed(work, item).update(state="open", owner=None)
    return record(work, "release", item=item, text=text)


@action(group="工作板", roles=TEAM)
def done(work, item: str, text: str):
    """登记已认领任务的结果。"""
    task = claimed(work, item)
    if task["kind"] == "challenge":
        raise ValueError("use resolve for challenges")
    task.update(state="done", result=text)
    return record(work, "done", item=item, text=text)


@action(group="工作板")
def resolve(work, item: str, text: str):
    """主会话裁决质疑。"""
    task = unfinished(work, item)
    if task["kind"] != "challenge":
        raise ValueError("main resolves challenges")
    task.update(state="done", result=text)
    return record(work, "resolve", item=item, text=text)
