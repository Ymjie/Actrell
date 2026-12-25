"""Work toward a goal with explicit criteria and a record of decisions."""

from ... import action, collect
from .. import results
from ..results import active, text

name = "solo"
version = "1.0"
description = "围绕目标记录进展、决策、成果和验收依据。"
instructions = "用 note 和 decide 记录进展。按条件登记 evidence，最后用 finish 选择成果版本。"


def initial_state(outcome: str, criteria: list[str] | None = None,
                  constraints: list[str] | None = None, expected: list[str] | None = None):
    return {**results.initial_records(outcome, criteria, constraints, expected), "history": [], "evidence": []}


def record(state, kind, message):
    entry = {"kind": kind, "text": text(message)}
    state["history"].append(entry)
    return entry


@action(group="进展", read_only=True)
def context(state):
    """查看目标、验收条件、当前版本和最近一条进展。"""
    return {**results.summary(state), "recent": state["history"][-1:]}


@action(group="进展", read_only=True)
def status(state):
    """查看进展历史、依据和最终验收记录。"""
    return {**results.summary(state), "history": state["history"], "evidence": state["evidence"],
            "completion": state.get("completion")}


@action(group="进展", available=active)
def note(state, text: str):
    """追加进度说明。"""
    return record(state, "note", text)


@action(group="进展", available=active)
def decide(state, reason: str):
    """记录决策和原因。"""
    return record(state, "decision", reason)


@action(group="进展", available=active)
def block(state, reason: str):
    """登记阻塞原因并暂停工作。"""
    state["status"] = "blocked"
    return record(state, "blocked", reason)


@action(group="进展", available=lambda state: state["status"] == "blocked")
def resume(state):
    """恢复已暂停的工作。"""
    state["status"] = "active"
    return record(state, "resumed", "恢复工作")


@action(group="验收", available=active, examples=[{"basis": "逐项核对一致"}])
def finish(state, versions: list[str] | None = None, basis: str | None = None):
    """验收选定版本并结束。单条件可直接提交 basis，默认选择预期成果的最新版本。"""
    state["completion"] = results.acceptance(state, versions, basis)
    state["status"] = "complete"
    return state["completion"]


@action(group="进展", available=lambda state: state["status"] in ("active", "blocked"))
def cancel(state, reason: str):
    """记录原因并取消工作。"""
    state["status"] = "cancelled"
    return record(state, "cancelled", reason)


actions = (context, status, note, decide, block, resume, finish, cancel, *collect(results))
