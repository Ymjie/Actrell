"""工作板的可见事件和任务分配。"""

from ...kernel import action
from .lib.board import event_for, record

TEAM = ("main", "member")


@action(group="工作板", roles=TEAM, mode="read")
def board(work, since: int | None = None):
    """读取当前工作板或游标之后的可见事件。"""
    return work.response(result=event_for(work, "board", {"since": since}))


@action(group="工作板", roles=TEAM)
def offer(work, text: str):
    """提出可领取的任务。"""
    return record(work, "offer", text=text)


@action(group="工作板", roles=TEAM)
def note(work, text: str):
    """记录共享说明。"""
    return record(work, "note", text=text)


@action(group="工作板", roles=TEAM)
def challenge(work, text: str):
    """提出需主会话裁决的质疑。"""
    return record(work, "challenge", text=text)


@action(group="工作板", roles=TEAM)
def message(work, to: str, text: str):
    """给指定成员留言。"""
    return record(work, "message", to=to, text=text)


@action(group="工作板", roles=TEAM)
def claim(work, item: str):
    """认领开放任务。"""
    return record(work, "claim", item=item)


@action(group="工作板", roles=TEAM)
def release(work, item: str, text: str):
    """释放已认领的任务并说明原因。"""
    return record(work, "release", item=item, text=text)


@action(group="工作板", roles=TEAM)
def done(work, item: str, text: str):
    """登记已认领任务的结果。"""
    return record(work, "done", item=item, text=text)


@action(group="工作板")
def resolve(work, item: str, text: str):
    """主会话裁决质疑。"""
    return record(work, "resolve", item=item, text=text)
