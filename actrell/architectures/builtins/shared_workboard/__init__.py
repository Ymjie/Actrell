"""A shared board, evolving facts and versioned evidence."""

from .... import action, collect
from ....atoms import revisions, transitions
from ..support import results, reviews
from ..support.results import active
from ..support.reviews import Verdict
from . import board, facts

used_atoms = (revisions, transitions)
authoring = "每个事项独立按 board.FLOW 流转。事实、成果、依据、复核各有修订分区。用 can_finish(state) 查询验收条件。"
name = "shared-workboard"
version = "2.0"
description = "认领共享事项、更新事实、裁决异议并按条件验收。"
instructions = (
    "成员可直接接续共享工作板。提议事项后由任意成员领取，提交结果或交还。"
    "管理工作用于维护事实、异议、成果与验收依据。独立复核必须由贡献者以外的实际人员完成。"
)


def initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None,
                  expected: list[str] | None = None, independent_review: bool = False):
    return {
        **results.initial_records(outcome, criteria, constraints, expected),
        "items": {}, "events": [], "facts": revisions.new(),
        "evidence": revisions.new(), "reviews": revisions.new(),
        "independent_review": independent_review,
    }


def evidence_for(state, criterion):
    if criterion is None and len(state["criteria"]) == 1:
        criterion = state["criteria"][0]
    current = results.latest_evidence(state).get(criterion)
    if current is None:
        raise ValueError("select a criterion with evidence")
    return current


def contributors(state, current):
    sources = revisions.lineage(state["artifacts"], current["versions"])
    return {current.get("author")} | {results.artifact(state, key).get("author") for key in sources}


def evidence_status(state, current):
    try:
        people = contributors(state, current)
    except ValueError:
        return "outdated"
    if state["independent_review"] and None in people:
        return "unnamed"
    return "review" if reviews.needed(state, current["id"]) else "ready"


def uncovered_outputs(state, current):
    covered = {key for row in current.values() for key in row["versions"]}
    return [name for name in state["expected"] if state["artifacts"]["latest"].get(name) not in covered]


def outputs_ready(state):
    try:
        results.selection(state, None)
    except ValueError:
        return False
    return True


def covered(state):
    if board.pending(state) or not outputs_ready(state):
        return False
    if len(state["criteria"]) == 1 and not state["independent_review"]:
        return True  # A single basis can be supplied with finish.
    current = results.latest_evidence(state)
    return (len(current) == len(state["criteria"]) and not uncovered_outputs(state, current)
            and all(evidence_status(state, row) == "ready" for row in current.values()))


FLOW = {"active": {"finish": ("complete", covered)}}


def can_finish(state):
    return transitions.can(state, FLOW, "finish")


def context(state):
    current = results.latest_evidence(state)
    summary = {
        **results.summary(state), "independent_review": state["independent_review"],
        "pending": board.pending(state), "cursor": len(state["events"]), "facts": len(state["facts"]["latest"]),
        "evidence": {criterion: row["id"] for criterion, row in current.items()},
    }
    summary["outstanding_outputs"] = uncovered_outputs(state, current)
    summary["open_facts"] = [row["fact_id"] for row in facts.questions(state)]
    summary["evidence_status"] = {key: evidence_status(state, row) for key, row in current.items()}
    return summary


def review_target(state):
    fallback = None
    for criterion, row in results.latest_evidence(state).items():
        status = evidence_status(state, row)
        if status == "review":
            return criterion
        if status == "ready":
            fallback = criterion
    return fallback


@action(group="验收", read_only=True, available=lambda state: bool(state["evidence"]["latest"]),
        examples=lambda state: [{"criterion": review_target(state) or next(iter(state["evidence"]["latest"]))}])
def review_brief(state, criterion: str | None = None):
    """查看指定条件的最新依据、关联版本及来源作者和最近复核。多项条件时指定 criterion。"""
    current = evidence_for(state, criterion)
    status = evidence_status(state, current)
    brief = {"evidence": current, "status": status, "independent_review": state["independent_review"]}
    if status != "outdated":
        brief["contributors"] = sorted(contributors(state, current) - {None})
        brief["references"] = {key: results.artifact(state, key)["ref"] for key in current["versions"]}
    last = reviews.latest(state, current["id"])
    if last:
        brief["last_review"] = last
    return brief


@action(group="验收", available=lambda state: active(state) and review_target(state) is not None,
        examples=lambda state: [{"criterion": review_target(state), "reviewer": "实际复核人",
                                 "verdict": "uncertain", "basis": "复核依据"}])
def review(state, verdict: Verdict, basis: str, reviewer: str | None = None, criterion: str | None = None):
    """复核一项条件的最新依据及关联版本。独立复核需要为依据、版本和复核人记名。"""
    current = evidence_for(state, criterion)
    record = reviews.record(state, current["id"], reviewer, verdict, basis, contributors(state, current))
    return {"evidence_id": current["id"], **record}


@action(group="验收", available=can_finish)
def finish(state, versions: list[str] | None = None, basis: str | None = None):
    """核对未完成的认领、未决异议、选定版本及最新依据的复核结果。"""
    completion = results.acceptance(state, versions, basis)
    for key in completion["evidence"]:
        if reviews.needed(state, key):
            raise ValueError("a current passing review is required")
    transitions.apply(state, FLOW, "finish")
    state["completion"] = completion
    return completion


actions = (*collect(board, facts, results), review_brief, review, finish)


def proposals(state):
    if active(state):
        return {"item": {"description": "提出共享事项", "submission": {"result": {"type": "string", "minLength": 1}}}}
    return {}


def prepare(state, work):
    return board.offer(state, work["objective"])["item_id"]


def receive(state, work, result):
    if work["kind"] == "item":
        key = work["binding"]
        board.claim(state, key, result["author"])
        board.done(state, key, result["values"]["result"])


def advance(state, flow):
    for work in flow.queued:
        flow.start(work, details={"item_id": work["binding"], "goal": state["outcome"]})
    forms = flow.forms("note", "challenge", "resolve", "add_fact", "update_fact", "publish", "evidence")
    details = context(state)
    if can_finish(state) and not any(w["kind"] for w in flow.active):
        forms["finish"] = flow.form("finish", exclusive=True)
    for criterion, row in results.latest_evidence(state).items():
        if evidence_status(state, row) in ("ready", "review"):
            forms["review-" + row["id"]] = flow.form("review", bind={"criterion": criterion})
    flow.offer("board", "维护共享事实、异议、依据或验收", forms, details=details)


def references(state):
    refs = {"board": board.board(state), "facts": facts.facts(state, history=True), "artifacts": results.artifacts(state)}
    for criterion, row in results.latest_evidence(state).items():
        refs[row["id"]] = review_brief(state, criterion)
    return refs


def completion(state):
    return state.get("completion")
