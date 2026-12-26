"""Break an outcome into tasks, with a separate decision on each submission."""

from .... import collect
from ....atoms import revisions, transitions
from ..support import results
from . import tasks

name = "task-submission-review"
version = "2.0"
used_atoms = (revisions, transitions)
authoring = "每项任务按 tasks.task_flow 流转。提交按任务修订，复核和决定绑定 submission_id。用 tasks.can_finish(state) 判断验收。"
description = "登记任务和提交，复核、退回或采纳结果。实际任务分派由调用者完成。"
instructions = (
    "主控按目标提议工作，仅转交单份说明与获准材料。需要交付文件时先登记版本，再随结果提交版本 ID。"
    "复核绑定确切提交，独立复核必须由成果及上游贡献者以外的实际人员完成。"
    "逐项采纳或退回，覆盖条件和预期成果后确认验收。"
)


def initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None,
                  expected: list[str] | None = None, independent_review: bool = False):
    return {**results.initial_records(outcome, criteria, constraints, expected),
            "tasks": {}, "submissions": revisions.new(), "reviews": revisions.new(),
            "decisions": {}, "independent_review": independent_review}


def context(state):
    task_summaries = {}
    rules = tasks.task_rules(state)
    for key, item in state["tasks"].items():
        summary = {field: item[field] for field in ("title", "status", "owner")}
        if transitions.can(item, rules, "review"):
            summary["next"] = "accept" if transitions.can(item, rules, "accept") else "review"
            if state["independent_review"]:
                summary["contributors"] = tasks.contributors(state, tasks.current(state, key))
        elif item["status"] == "rejected":
            summary["next"] = "revise"
        elif item["status"] == "pending":
            summary["next"] = "execute" if item["owner"] else "assign"
        task_summaries[key] = summary
    return {**results.summary(state), "tasks": task_summaries, "independent_review": state["independent_review"],
            "gaps": tasks.remaining(state)}


actions = (*collect(tasks), results.artifacts)


def proposals(state):
    if not results.active(state):
        return {}
    return {"task": {"description": "提出待执行任务，按需指定负责人及预期成果名",
                     "inputs": {"owner": {"type": "string", "required": False},
                                "expected": {"type": "array", "items": {"type": "string"}, "default": []}},
                     "handler": "submit", "bound": ["task_id"]}}


def prepare(state, work):
    task = tasks.create_task(state, work["objective"], **work["inputs"])
    key = task["task_id"]
    state["tasks"][key]["contract"] = {k: work[k] for k in ("submission", "requirements", "acceptance", "materials", "review")}
    return key


def delivery(flow, key):
    bind = {"task_id": key}
    return {"deliver": flow.form("submit", bind=bind),
            "publish": flow.form("publish", bind=bind, more=True),
            "withdraw": flow.form("withdraw", bind=bind, auxiliary=True)}


def advance(state, flow):
    for work in flow.queued:
        key = work["binding"]
        flow.start(work, forms=delivery(flow, key), details=tasks.assignment(state, key))
    for key, item in state["tasks"].items():
        if item["status"] == "rejected":
            slot = "revise:" + tasks.current(state, key)["submission_id"]
            flow.offer(slot, "修改 · " + item["title"], delivery(flow, key), details=tasks.assignment(state, key),
                       **item["contract"])
        elif item["status"] == "submitted":
            latest = tasks.current(state, key)
            slot = latest["submission_id"] + ":" + str(len(latest["reviews"]))
            forms = {"review": flow.form("review", bind={"task_id": key}),
                     "reject": flow.form("reject", bind={"task_id": key})}
            if transitions.can(item, tasks.task_rules(state), "accept"):
                forms["accept"] = flow.form("accept", bind={"task_id": key})
            details = tasks.assignment(state, key)
            ref = item["result_ref"]
            flow.offer(slot, "复核与决定 · " + item["title"], forms, details=details, materials=[ref],
                       acceptance=item["contract"]["acceptance"])
    if tasks.can_finish(state):
        flow.offer("finish", "验收已采纳的交付", flow.forms("finish"), details=context(state))


def work_current(state, work):
    details = work.get("details") or {}
    if "submission" in details:
        key = details["task_id"]
        return (state["tasks"][key]["status"] == "submitted" and
                tasks.current(state, key)["submission_id"] == details["submission"]["submission_id"])
    return True


def receive(state, work, result):
    if result["form"] == "deliver":
        key = work["details"]["task_id"]
        state["tasks"][key]["result_ref"] = result["result_id"]


def rejected(state, work, review):
    if work["details"].get("task_id"):
        tasks.withdraw(state, work["details"]["task_id"], review["values"]["basis"])


def references(state):
    return {"artifacts": results.artifacts(state), **{key: tasks.tasks(state, key) for key in state["tasks"]}}


def completion(state):
    return state.get("completion")
