"""Work toward a goal with explicit criteria and a record of decisions."""

from ... import action, collect
from ...atoms import revisions, transitions
from .support import results
from .support.values import text
from .support.results import active

name = "goal-acceptance"
version = "2.0"
used_atoms = (revisions, transitions)
authoring = "工作状态由 FLOW 约束。history 保存进展，artifacts 和 evidence 分别按成果名和验收条件修订。"
description = "记录目标、进展、决策、成果和依据，按条件验收。"
instructions = "按条件登记依据和成果，核实后提交验收决定。暂停时可以恢复或取消。"


FLOW = {
    "active": {"block": "blocked", "finish": "complete", "cancel": "cancelled"},
    "blocked": {"resume": "active", "cancel": "cancelled"},
}


def initial_state(outcome: str, criteria: list[str] | None = None,
                  constraints: list[str] | None = None, expected: list[str] | None = None):
    return {**results.initial_records(outcome, criteria, constraints, expected), "history": [], "evidence": revisions.new()}


def record(state, kind, message):
    entry = {"kind": kind, "text": text(message)}
    state["history"].append(entry)
    return entry


@action(group="进展", read_only=True)
def context(state):
    """查看目标、验收条件、当前版本和最近一条进展。"""
    return {**results.summary(state), "recent": state["history"][-1:],
            "transitions": transitions.allowed(state, FLOW)}


@action(group="进展", read_only=True)
def status(state):
    """查看进展历史、依据和最终验收记录。"""
    return {**results.summary(state), "history": state["history"],
            "evidence": [row["value"] for row in revisions.history(state["evidence"])],
            "completion": state.get("completion")}


@action(group="进展", available=active)
def note(state, text: str):
    """追加进度说明。"""
    return record(state, "note", text)


@action(group="进展", available=active)
def decide(state, reason: str):
    """记录决策和原因。"""
    return record(state, "decision", reason)


@action(group="进展", available=lambda state: transitions.can(state, FLOW, "block"))
def block(state, reason: str):
    """登记阻塞原因并暂停工作。"""
    transitions.apply(state, FLOW, "block")
    return record(state, "blocked", reason)


@action(group="进展", available=lambda state: transitions.can(state, FLOW, "resume"))
def resume(state):
    """恢复已暂停的工作。"""
    transitions.apply(state, FLOW, "resume")
    return record(state, "resumed", "恢复工作")


@action(group="验收", available=lambda state: transitions.can(state, FLOW, "finish"), examples=[{"basis": "逐项核对一致"}])
def finish(state, versions: list[str] | None = None, basis: str | None = None):
    """验收选定版本并结束。单条件可直接提交 basis，默认选择预期成果的最新版本。"""
    state["completion"] = results.acceptance(state, versions, basis)
    transitions.apply(state, FLOW, "finish")
    return state["completion"]


@action(group="进展", available=lambda state: transitions.can(state, FLOW, "cancel"))
def cancel(state, reason: str):
    """记录原因并取消工作。"""
    transitions.apply(state, FLOW, "cancel")
    return record(state, "cancelled", reason)


actions = (context, status, note, decide, block, resume, finish, cancel, *collect(results))


def advance(state, flow):
    forms = flow.forms("note", "decide", "block", "resume", "cancel", "publish", "evidence", "finish")
    if forms:
        flow.offer("goal", state["outcome"], forms, details=context(state), requirements=state["constraints"])


def references(state):
    return {"history": status(state), "artifacts": results.artifacts(state)}


def completion(state):
    return state.get("completion")
