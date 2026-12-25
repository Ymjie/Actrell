"""A shared board, evolving facts and versioned evidence."""

from ... import action, collect
from .. import results
from ..results import Verdict, active
from . import board, facts

name = "shared-work"
version = "1.0"
description = "在工作板认领事项、积累事实、解决异议，按成果和依据验收。"
instructions = (
    "用 offer、claim 和 done 推进事项，用 facts 查阅事实，challenge 和 resolve 记录异议与决议。"
    "按验收条件提交 evidence，处理完认领和异议后用 finish 验收。"
)


def initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None,
                  expected: list[str] | None = None, independent_review: bool = False):
    return {
        **results.initial_records(outcome, criteria, constraints, expected),
        "items": {}, "events": [], "facts": {}, "evidence": [], "reviews": {},
        "independent_review": independent_review,
    }


def context(state):
    return {
        **results.summary(state), "independent_review": state["independent_review"],
        "pending": board.pending(state), "cursor": len(state["events"]), "facts": len(state["facts"]),
        "evidence": {entry["criterion"]: entry["id"] for entry in state["evidence"]},
    }


@action(group="验收", available=lambda state: active(state) and bool(state["evidence"]))
def review(state, verdict: Verdict, basis: str, reviewer: str | None = None, criterion: str | None = None):
    """复核一项条件的最新依据及关联版本。独立复核需要为依据、版本和复核人记名。"""
    if criterion is None and len(state["criteria"]) == 1:
        criterion = state["criteria"][0]
    current = next((row for row in reversed(state["evidence"]) if row["criterion"] == criterion), None)
    if current is None:
        raise ValueError("select a criterion with evidence")
    contributors = {current.get("author")}
    for key in results.lineage(state, current["versions"]):
        contributors.add(state["artifacts"][key].get("author"))
    record = results.review_record(state, reviewer, verdict, basis, contributors)
    state["reviews"].setdefault(current["id"], []).append(record)
    return {"evidence_id": current["id"], **record}


@action(group="验收", available=active)
def finish(state, versions: list[str] | None = None, basis: str | None = None):
    """核对未完成的认领、未决异议、选定版本及最新依据的复核结果。"""
    outstanding = board.pending(state)
    if outstanding:
        raise ValueError(f"unresolved board items: {outstanding}")
    completion = results.acceptance(state, versions, basis)
    for key in completion["evidence"]:
        results.check_reviews(state, state["reviews"].get(key, []))
    state.update(status="complete", completion=completion)
    return completion


actions = (*collect(board, facts, results), review, finish)
