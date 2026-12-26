"""Two analysts disclose their answers together, then discuss only if needed."""

from ... import action
from ...atoms import collection, transitions
from .support.values import text

name = "independent-analysis"
version = "2.0"
used_atoms = (collection, transitions)
authoring = "每轮 inbox 独立收件。用 pending(state)、ready(state)、published(state) 查询进度和公开结果。"
description = "两人先独立分析，再分轮公开与讨论，结束时可保留分歧。"
instructions = (
    "主 Agent 独占实例。每轮为每人新建独立空白会话，仅转发该人的工作说明与获准材料。"
    "禁止继承主会话、共用会话或用署名模拟独立参与者。无法满足时报告受阻。"
    "逐份登记真实回答。收齐后推进以统一公开。发现受控轮次违规须在最终推进前提出纠错。"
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
    status = "waiting" if waiting(state) else "ready" if ready(state) else "complete"
    return {
        "question": state["question"], "round": row["round"], "phase": row["phase"],
        "status": status,
        "pending": pending(state),
        "consensus": state["consensus"],
        "collaboration": {"participants": len(state["participants"]), "communication": COMMUNICATION[row["phase"]],
                          "instructions": GUIDANCE.get(row["phase"], "查看公开结论")},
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
            "instructions": GUIDANCE[phase] + "仅处理指定材料，禁止访问 Actrell、实例存储和未指定的文件。"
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


def proposals(state):
    rounds = [r["round"] for r in state["rounds"] if not r.get("invalid") and COMMUNICATION[r["phase"]] != "open"]
    if rounds:
        return {"correction": {"description": "报告违规并从该轮重做", "exclusive": True, "handler": "report_violation", "bound": ["round"],
                               "inputs": {"round": {"enum": rounds}}}}
    return {}


def advance(state, flow):
    corrections = [w for w in flow.active if w["kind"] == "correction"]
    if corrections:
        for work in flow.queued:
            flow.start(work, forms={"correct": flow.form("report_violation", bind=work["inputs"])})
        return
    if ready(state):
        publish(state, state["rounds"][-1]["round"])
    if waiting(state):
        plan = round_plan(state)
        for assignment in plan["assignments"]:
            member = assignment["participant"]
            bind = {"round": plan["round"], "participant": member}
            flow.offer(f"{plan['round']}:{member}", f"{member} · {state['question']}",
                       {"answer": flow.form("submit", bind=bind)}, details=assignment)


def references(state):
    return {"published": published(state)}


def completion(state):
    if state["status"] == "complete":
        return {"consensus": state["consensus"], "published": published(state)}


def visible(state, work, result):
    if result["form"] != "answer":
        return True
    number = work["forms"]["answer"]["bind"]["round"]
    row = state["rounds"][number - 1]
    return row["inbox"]["sealed"] and not row.get("invalid")
