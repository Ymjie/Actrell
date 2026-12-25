"""Two analysts disclose their answers together, then discuss only if needed."""

from ... import action
from ...collaboration import Communication, Execution, Participants, Workspace
from ..results import text

name = "independent-consensus"
version = "1.0"
description = "两人独立分析，收齐后统一公开，有分歧时进入受控讨论和开放交流。"
instructions = (
    "由可信宿主调用 round_plan 并按人分发任务，隔离工作会话与实例存储。"
    "每份 submit 回执须包含实际会话、能力和可公开的 conclusion、basis。"
    "收齐后用 publish 统一公开，published 查询有效结果。发现通信违规用 report_violation 重开。"
)

PHASES = {
    "analysis": Communication("isolated", preferred=("parallel",)),
    "discussion": Communication("managed", preferred=("parallel",)),
    "deliberation": Communication("open"),
}
GUIDANCE = {
    "analysis": "仅依据分配的材料独立判断。",
    "discussion": "对照已公开的分歧重新核算，通过本轮依据回应对方。",
    "deliberation": "可与对方直接讨论，根据公开材料给出最终判断。",
}


def new_round(number, phase):
    return {"round": number, "phase": phase, "status": "waiting", "receipts": {}}


def initial_state(question: str, materials: list[str] | None = None,
                  participants: dict[str, str] | None = None, private: dict[str, list[str]] | None = None):
    if participants is None:
        participants = {"A": "分析员", "B": "分析员"}
    if len(participants) != 2:
        raise ValueError("expected two participants")
    if private and not private.keys() <= participants.keys():
        raise ValueError("unknown private recipient")
    return {
        "question": text(question), "participants": Participants(participants).roles,
        "workspace": {"shared": materials or [], "private": private or {}},
        "rounds": [new_round(1, "analysis")], "consensus": None,
    }


def execution(state):
    row = state["rounds"][-1]
    return Execution(row["round"], Participants(state["participants"]), PHASES[row["phase"]], row["receipts"])


def waiting(state):
    return state["rounds"][-1]["status"] == "waiting"


def ready(state):
    return waiting(state) and not execution(state).pending()


def context(state):
    row = state["rounds"][-1]
    work = execution(state)
    return {
        "question": state["question"], "round": row["round"], "phase": row["phase"],
        "status": "ready" if ready(state) else row["status"], "pending": work.pending(),
        "consensus": state["consensus"],
        "requirements": work.communication.requirements(),
    }


@action(group="公开", read_only=True)
def published(state):
    """查询已统一公开且仍然有效的各轮结论和依据。"""
    return [
        {"round": row["round"], "phase": row["phase"],
         "results": {member: item["result"] for member, item in row["receipts"].items()}}
        for row in state["rounds"] if row["status"] in ("published", "complete")
    ]


@action(group="执行", read_only=True, available=waiting)
def round_plan(state, capabilities: list[str] | None = None):
    """宿主提供能力，读取本轮缺口和未完成任务。每个工作会话只接收自己的 assignment。"""
    work = execution(state)
    workspace = Workspace(**state["workspace"])
    phase = state["rounds"][-1]["phase"]
    history = published(state)

    def assignment(member):
        inputs = workspace.inputs(member, history, include_private=work.communication.mode != "open")
        return {
            "phase": phase, "task": state["question"], "inputs": inputs,
            "instructions": GUIDANCE[phase] + "返回含 conclusion 和 basis 两个字符串的 JSON 对象。两项都将公开。",
        }

    return work.plan(capabilities or [], assignment)


@action(group="执行", available=lambda state: waiting(state) and not ready(state))
def submit(state, round: int, participant: str, session: str, capabilities: list[str], result: dict[str, str]):
    """宿主登记一次执行回执。result 须含可公开的 conclusion（结论）和 basis（依据）。"""
    if set(result) != {"conclusion", "basis"}:
        raise ValueError("expected conclusion and basis")
    answer = {key: text(value) for key, value in result.items()}
    prior = (item["session"] for row in state["rounds"][:-1] for item in row["receipts"].values())
    return execution(state).submit(round, participant, session, capabilities, answer, prior_sessions=prior)


@action(group="公开", available=ready)
def publish(state, round: int):
    """统一公开本轮两份结果。结论一致即结束，有分歧依次转入受控讨论、开放交流。"""
    row = state["rounds"][-1]
    if row["round"] != round:
        raise ValueError("stale round")
    conclusions = {receipt["result"]["conclusion"] for receipt in row["receipts"].values()}
    if len(conclusions) == 1 or row["phase"] == "deliberation":
        row["status"] = "complete"
        state["consensus"] = conclusions.pop() if len(conclusions) == 1 else None
    else:
        row["status"] = "published"
        phase = "discussion" if row["phase"] == "analysis" else "deliberation"
        state["rounds"].append(new_round(round + 1, phase))
    return context(state)


@action(group="执行")
def report_violation(state, round: int, reason: str):
    """报告受控轮次的通信违规。作废本轮及其后续结果，从受影响阶段用新轮号重新执行。"""
    rounds = state["rounds"]
    if not 1 <= round <= len(rounds):
        raise ValueError("unknown round")
    affected = rounds[round - 1]
    if affected["status"] == "invalid" or PHASES[affected["phase"]].mode == "open":
        raise ValueError("expected a valid controlled round")
    affected["violation"] = text(reason)
    for row in rounds[round - 1:]:
        row["status"] = "invalid"
    state["consensus"] = None
    rounds.append(new_round(len(rounds) + 1, affected["phase"]))
    return context(state)
