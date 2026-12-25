"""A shared board, evolving facts and versioned evidence."""

from ... import action, collect
from .. import results
from ..results import Verdict, active
from ...atoms import facts
from ...composition import guard_writes
from . import board

used_atoms = (facts,)
name = "shared-work"
version = "1.1"
description = "在工作板认领事项、积累事实、解决异议，按成果和依据验收。"
instructions = (
    "按需分工，可自由交流。成员凭项目位置、命令路径、实例 ID 和职责直接接续，无法接入时由主 Agent 代办。"
    "用 board 和上次的 cursor 读取变化。关键事实用 add_fact、update_fact 共享，异议用 challenge 登记。"
    "独立复核时设置 independent_review=true，由贡献者以外的另一位实际参与者核对，禁止用多个署名代替。主 Agent 处理未结事项，按条件验收。文字任务只传 outcome，默认以目标验收。交付版本时才指定 expected。"
)


def initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None,
                  expected: list[str] | None = None, independent_review: bool = False):
    return {
        **results.initial_records(outcome, criteria, constraints, expected),
        "items": {}, "events": [], **facts.initial_state(), "evidence": [], "reviews": {},
        "independent_review": independent_review,
    }


def latest(state):
    return {row["criterion"]: row for row in state["evidence"]}


def evidence_for(state, criterion):
    if criterion is None and len(state["criteria"]) == 1:
        criterion = state["criteria"][0]
    current = latest(state).get(criterion)
    if current is None:
        raise ValueError("select a criterion with evidence")
    return current


def contributors(state, current):
    sources = results.lineage(state, current["versions"])
    return {current.get("author")} | {state["artifacts"][key].get("author") for key in sources}


def evidence_status(state, current):
    try:
        people = contributors(state, current)
    except ValueError:
        return "outdated"
    if state["independent_review"] and None in people:
        return "unnamed"
    reviews = state["reviews"].get(current["id"], [])
    return "review" if results.needs_review(state, reviews) else "ready"


def uncovered_outputs(state, current):
    covered = {key for row in current.values() for key in row["versions"]}
    return [name for name in state["expected"] if state["latest"].get(name) not in covered]


def outputs_ready(state):
    try:
        results.selection(state, None)
    except ValueError:
        return False
    return True


def can_finish(state):
    if not active(state) or board.pending(state) or not outputs_ready(state):
        return False
    if len(state["criteria"]) == 1 and not state["independent_review"]:
        return True  # A single basis can be supplied with finish.
    current = latest(state)
    return (len(current) == len(state["criteria"]) and not uncovered_outputs(state, current)
            and all(evidence_status(state, row) == "ready" for row in current.values()))


def context(state):
    current = latest(state)
    summary = {
        **results.summary(state), "independent_review": state["independent_review"],
        "pending": board.pending(state), "cursor": len(state["events"]), "facts": len(state["facts"]),
        "evidence": {criterion: row["id"] for criterion, row in current.items()},
    }
    if not active(state):
        summary["completion"] = state["completion"]
        summary["collaboration"] = {"instructions": ["已验收，用 board、facts 或 artifacts 查阅工作记录。"]}
        return summary

    items = state["items"]
    opened = [key for key, item in items.items() if item["status"] == "open"]
    claimed = {key: item["owner"] for key, item in items.items() if item["status"] == "claimed"}
    disputed = [key for key, item in items.items() if item["status"] == "disputed"]
    questions = [row["fact_id"] for row in facts.questions(state)]
    evidence = {row["id"]: evidence_status(state, row) for row in current.values()}
    steps = []
    if not items:
        steps.append("可用 offer 发布适合分工的事项，简单工作可自行完成。")
    if opened:
        steps.append("用 board 查看事项，claim 成功后执行。开放建议可以保留。")
    if claimed:
        steps.append("负责人用 done 登记结果，无法继续时 release 交还。")
    if disputed:
        steps.append("核对异议后用 resolve 记录裁决。")
    if questions:
        steps.append("用 questions 查未决问题，update_fact 记录核对结果。")
    if not outputs_ready(state):
        steps.append("用 publish 补齐预期成果或更新过期来源，并记录作者。")
    if (len(current) < len(state["criteria"]) or uncovered_outputs(state, current)
            or {"unnamed", "outdated"}.intersection(evidence.values())):
        steps.append("按条件用 evidence 补充或更新依据，关联最新版本。独立复核时为依据及各级成果记名。")
    if "review" in evidence.values():
        steps.append("用 review_brief 取依据和贡献者，独立复核交给贡献者以外的实际参与者，用 review 登记。")
    if can_finish(state):
        steps.append("核对覆盖范围后用 finish 验收。单条件且无需独立复核时可直接传 basis。")
    summary["collaboration"] = {
        "communication": "open", "open": opened, "claimed": claimed, "disputed": disputed,
        "questions": questions, "evidence": evidence, "instructions": steps,
        "outstanding_outputs": uncovered_outputs(state, current),
    }
    return summary


def review_target(state):
    fallback = None
    for criterion, row in latest(state).items():
        status = evidence_status(state, row)
        if status == "review":
            return criterion
        if status == "ready":
            fallback = criterion
    return fallback


@action(group="验收", read_only=True, available=lambda state: bool(state["evidence"]),
        examples=lambda state: [{"criterion": review_target(state) or state["evidence"][-1]["criterion"]}])
def review_brief(state, criterion: str | None = None):
    """查看指定条件的最新依据、关联版本及来源作者和最近复核。多项条件时指定 criterion。"""
    current = evidence_for(state, criterion)
    status = evidence_status(state, current)
    brief = {"evidence": current, "status": status, "independent_review": state["independent_review"]}
    if status != "outdated":
        brief["contributors"] = sorted(contributors(state, current) - {None})
        brief["references"] = {key: state["artifacts"][key]["ref"] for key in current["versions"]}
    reviews = state["reviews"].get(current["id"], [])
    if reviews:
        brief["last_review"] = reviews[-1]
    return brief


@action(group="验收", available=lambda state: active(state) and review_target(state) is not None,
        examples=lambda state: [{"criterion": review_target(state), "reviewer": "实际复核人",
                                 "verdict": "uncertain", "basis": "复核依据"}])
def review(state, verdict: Verdict, basis: str, reviewer: str | None = None, criterion: str | None = None):
    """复核一项条件的最新依据及关联版本。独立复核需要为依据、版本和复核人记名。"""
    current = evidence_for(state, criterion)
    record = results.review_record(state, reviewer, verdict, basis, contributors(state, current))
    state["reviews"].setdefault(current["id"], []).append(record)
    return {"evidence_id": current["id"], **record}


@action(group="验收", available=can_finish)
def finish(state, versions: list[str] | None = None, basis: str | None = None):
    """核对未完成的认领、未决异议、选定版本及最新依据的复核结果。"""
    completion = results.acceptance(state, versions, basis)
    for key in completion["evidence"]:
        results.check_reviews(state, state["reviews"].get(key, []))
    state.update(status="complete", completion=completion)
    return completion


actions = (*collect(board), *guard_writes(facts, active), *collect(results), review_brief, review, finish)
