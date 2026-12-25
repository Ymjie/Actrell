"""Two analysts disclose their answers together, then discuss only if needed."""

from ... import action
from ...atoms import collection, transitions
from ...atoms._values import text

name = "independent-consensus"
version = "3.0"
used_atoms = (collection, transitions)
authoring = "每轮 inbox 独立收件。用 pending(state)、ready(state)、published(state) 查询进度和公开结果。"
description = "两人独立分析，收齐后统一公开，有分歧时进入受控讨论和开放交流。"
instructions = (
    "仅主 Agent 持有实例。question 包括共同问题和结论格式。成员名会公开，私有材料仅填入对应成员的 private。"
    "每轮为两位分析员各建一个真实的新会话，从空白上下文开始，禁止继承主会话或用多个署名代替。只转发各自的 round_plan 任务，保留文件访问限制。"
    "无法组织独立会话时保留进度并报告缺口。用 submit 登记实际回答，收齐后 publish，二者均须填写当前 round。"
    "结论一致或开放交流结束后用 published 交付。发现受控轮次违规时用 report_violation 重开。"
)

COMMUNICATION = {"analysis": "isolated", "discussion": "managed", "deliberation": "open"}
GUIDANCE = {
    "analysis": "仅依据分配的材料独立判断，提交前禁止与其他成员交换信息。",
    "discussion": "仅通过已公开的结果了解对方意见，在本轮依据中回应分歧。",
    "deliberation": "可与对方直接讨论，根据公开材料给出最终判断。",
}


# The phase reached by agreement or disagreement determines the next roster.
PHASES = {
    "analysis": {"agree": "complete", "disagree": "discussion"},
    "discussion": {"agree": "complete", "disagree": "deliberation"},
    "deliberation": {"agree": "complete", "disagree": "complete"},
    "complete": {},
}
for edges in PHASES.values():
    edges.update(restart_analysis="analysis", restart_discussion="discussion")


def start_round(state):
    state["rounds"].append({
        "round": len(state["rounds"]) + 1, "phase": state["status"],
        "inbox": collection.new(state["participants"]),
    })


def initial_state(question: str, materials: list[str] | None = None,
                  participants: dict[str, str] | None = None, private: dict[str, list[str]] | None = None):
    if participants is None:
        participants = {"A": "分析员", "B": "分析员"}
    if len(participants) != 2:
        raise ValueError("expected two participants")
    if any(member != text(member) or not role.strip() for member, role in participants.items()):
        raise ValueError("expected a participant name and role")
    if private and not private.keys() <= participants.keys():
        raise ValueError("unknown private recipient")
    state = {
        **transitions.new("analysis"), "question": text(question), "participants": participants,
        "workspace": {"shared": materials or [], "private": private or {}},
        "rounds": [], "consensus": None,
    }
    start_round(state)
    return state


def pending(state):
    return collection.missing(state["rounds"][-1]["inbox"])


def waiting(state):
    return bool(pending(state))


def ready(state):
    return transitions.can(state, PHASES, "agree") and collection.ready(state["rounds"][-1]["inbox"])


def context(state):
    row = state["rounds"][-1]
    if waiting(state):
        status = "waiting"
        steps = ["用 round_plan 取剩余任务，为每名待办成员新建独立上下文，仅转发其任务。",
                 GUIDANCE[row["phase"]], "逐份 submit，填写 round、participant、conclusion 和 basis。"]
    elif ready(state):
        status = "ready"
        steps = ["本轮已收齐，用 publish 并填写 round 统一公开，读取下一阶段。"]
    else:
        status = "complete"
        steps = ["用 published 交付双方最终意见和未解决的分歧。" if state["consensus"] is None
                 else "用 published 查看双方依据并交付共识。"]
    return {
        "question": state["question"], "round": row["round"], "phase": row["phase"],
        "status": status,
        "pending": pending(state),
        "consensus": state["consensus"],
        "collaboration": {"participants": len(state["participants"]), "communication": COMMUNICATION[row["phase"]],
                          "instructions": steps},
    }


@action(group="公开", read_only=True)
def published(state):
    """查询已统一公开且仍然有效的各轮结论和依据。"""
    return [
        {"round": row["round"], "phase": row["phase"],
         "results": {member: item["result"] for member, item in collection.entries(row["inbox"]).items()}}
        for row in state["rounds"] if row["inbox"]["sealed"] and not row.get("invalid")
    ]


@action(group="执行", read_only=True, available=waiting)
def round_plan(state):
    """获取本轮待完成任务。主 Agent 只向每个成员转发该成员的一份 assignment。"""
    row = state["rounds"][-1]
    workspace = state["workspace"]
    phase = row["phase"]
    history = published(state)
    assignments = []
    for member in pending(state):
        inputs = {"shared": workspace["shared"], "published": history}
        if COMMUNICATION[phase] != "open":
            inputs["private"] = workspace["private"].get(member, [])
        assignments.append({
            "participant": member, "role": state["participants"][member],
            "phase": phase, "task": state["question"], "inputs": inputs,
            "instructions": GUIDANCE[phase] + "仅处理指定材料，禁止访问 Trellis、实例存储和未指定的文件。"
                            "材料已在消息中时，直接作答，禁止浏览目录或读写文件。"
                            "返回含 conclusion 和 basis 两个字符串的 JSON 对象。两项都将公开。",
        })
    return {"round": row["round"], "assignments": assignments}


def submission_example(state):
    return [{"round": state["rounds"][-1]["round"], "participant": pending(state)[0],
             "conclusion": "成员的实际结论", "basis": "成员提供的依据"}]


@action(group="执行", available=waiting, examples=submission_example)
def submit(state, round: int, participant: str, conclusion: str, basis: str, session: str | None = None):
    """登记一名成员的可公开结论和依据。取得真实会话标识时填入 session，否则省略。"""
    row = state["rounds"][-1]
    if row["round"] != round:
        raise ValueError("stale round")
    answer = {"result": {"conclusion": text(conclusion), "basis": text(basis)}}
    if session is not None:
        session = text(session)
        if any(item.get("session") == session for r in state["rounds"] for item in r["inbox"]["entries"].values()):
            raise ValueError("duplicate session")
        answer["session"] = session
    collection.put(row["inbox"], participant, answer)
    remaining = pending(state)
    return {"round": round, "status": "waiting" if remaining else "ready", "pending": remaining}


@action(group="公开", available=ready, examples=lambda state: [{"round": state["rounds"][-1]["round"]}])
def publish(state, round: int):
    """用当前轮号 round 统一公开两份结果。结论一致即结束，有分歧依次转入受控讨论、开放交流。"""
    row = state["rounds"][-1]
    if row["round"] != round:
        raise ValueError("stale round")
    answers = collection.seal(row["inbox"])
    conclusions = {answer["result"]["conclusion"] for answer in answers.values()}
    agreed = len(conclusions) == 1
    phase = transitions.apply(state, PHASES, "agree" if agreed else "disagree")
    if phase == "complete":
        state["consensus"] = conclusions.pop() if agreed else None
    else:
        start_round(state)
    return context(state)


def violation_example(state):
    affected = next(row for row in reversed(state["rounds"])
                    if not row.get("invalid") and COMMUNICATION[row["phase"]] != "open")
    return [{"round": affected["round"], "reason": "成员提前交换了未公开的结果"}]


@action(group="执行", examples=violation_example)
def report_violation(state, round: int, reason: str):
    """报告受控轮次的通信违规。作废本轮及其后续结果，从受影响阶段用新轮号重新执行。"""
    rounds = state["rounds"]
    if not 1 <= round <= len(rounds):
        raise ValueError("unknown round")
    affected = rounds[round - 1]
    if affected.get("invalid") or COMMUNICATION[affected["phase"]] == "open":
        raise ValueError("expected a valid controlled round")
    affected["violation"] = text(reason)
    for row in rounds[round - 1:]:
        row["invalid"] = True
    state["consensus"] = None
    transitions.apply(state, PHASES, "restart_" + affected["phase"])
    start_round(state)
    return context(state)
