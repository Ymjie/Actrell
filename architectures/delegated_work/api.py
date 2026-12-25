"""Submissions bind text, selected versions and decisions to one logical task."""

from ... import action
from .. import results
from ..results import Verdict, active, distinct, lineage, text

EDITABLE = ("pending", "rejected")


def has_editable(state):
    return active(state) and any(task["status"] in EDITABLE for task in state["tasks"].values())


def has_submission(state):
    return active(state) and any(task["status"] == "submitted" for task in state["tasks"].values())


def task_for(state, task_id, statuses):
    task = state["tasks"].get(task_id)
    if not task or task["status"] not in statuses:
        raise ValueError(f"task {task_id} must be in {statuses}")
    return task


@action(group="任务", available=active, examples=[{"title": "核对订单", "expected": ["orders"]}])
def create_task(state, title: str, question: str = "", responsibility: str = "",
                owner: str | None = None, expected: list[str] | None = None):
    """登记任务、可选负责人和预期成果名称。"""
    key = f"T{len(state['tasks']) + 1}"
    task = {
        "task_id": key, "title": text(title), "question": question, "responsibility": responsibility,
        "owner": text(owner) if owner is not None else None,
        "expected": [results.artifact_name(name) for name in distinct(expected)],
        "status": "pending", "submissions": [],
    }
    state["tasks"][key] = task
    return task


@action(group="任务", read_only=True)
def tasks(state, task_id: str | None = None):
    """查看任务、历次提交、复核和采纳决定。"""
    if task_id is None:
        return list(state["tasks"].values())
    if task_id not in state["tasks"]:
        raise ValueError("unknown task")
    return state["tasks"][task_id]


@action(group="成果", available=has_editable)
def publish(state, task_id: str, name: str, ref: str, sources: list[str] | None = None,
            description: str = "", author: str | None = None):
    """为待提交任务登记成果。跨任务来源须选用已采纳的版本。"""
    task_for(state, task_id, EDITABLE)
    previous = state["latest"].get(results.artifact_name(name))
    if previous:
        owner = state["artifacts"][previous]["task_id"]
        if owner != task_id and state["tasks"][owner]["status"] != "withdrawn":
            raise ValueError("another task owns this artifact name")
    item = results.register(state, name, ref, sources, description, author)
    for key in item["sources"]:
        source = state["artifacts"][key]["task_id"]
        if source != task_id:
            other = task_for(state, source, ("accepted",))
            if key not in other["submissions"][-1]["versions"]:
                raise ValueError(f"source outside accepted submission: {key}")
    item["task_id"] = task_id
    return item


def check_versions(state, task, versions):
    lineage(state, versions)
    names = set()
    for key in versions:
        item = state["artifacts"][key]
        if item["task_id"] != task["task_id"]:
            raise ValueError(f"version belongs to another task: {key}")
        names.add(item["name"])
    missing = set(task["expected"]) - names
    if missing:
        raise ValueError(f"missing task outputs: {sorted(missing)}")


@action(group="任务", available=has_editable)
def submit(state, task_id: str, result: str, versions: list[str] | None = None,
           submitter: str | None = None, basis: str = "", criteria: list[str] | None = None):
    """按任务提交结果和选定版本。多项验收条件用 criteria 声明本次覆盖范围。"""
    task = task_for(state, task_id, EDITABLE)
    versions = distinct(versions)
    check_versions(state, task, versions)
    covered = distinct(criteria)
    if criteria is None and len(state["criteria"]) == 1:
        covered = list(state["criteria"])
    if not set(covered) <= set(state["criteria"]):
        raise ValueError("unknown criterion")
    submitter = text(submitter) if submitter is not None else task["owner"]
    if state["independent_review"] and not submitter:
        raise ValueError("independent review requires a named submitter")
    submission = {
        "task_id": task_id, "attempt": len(task["submissions"]) + 1, "result": text(result),
        "submitter": submitter, "basis": basis, "criteria": covered, "versions": versions, "reviews": [],
    }
    task["submissions"].append(submission)
    task["status"] = "submitted"
    return submission


@action(group="审核", available=has_submission)
def review(state, task_id: str, verdict: Verdict, basis: str, reviewer: str | None = None):
    """复核当前提交。开启独立复核时，复核人须独立于提交人、成果及上游作者。"""
    task = task_for(state, task_id, ("submitted",))
    submission = task["submissions"][-1]
    contributors = {submission["submitter"]}
    for key in lineage(state, submission["versions"]):
        item = state["artifacts"][key]
        upstream = state["tasks"][item["task_id"]]["submissions"][-1]["submitter"]
        contributors.add(upstream)
        if "author" in item:
            contributors.add(item["author"])
    record = results.review_record(state, reviewer, verdict, basis, contributors)
    submission["reviews"].append(record)
    return record


@action(group="审核", available=has_submission)
def accept(state, task_id: str, reason: str = ""):
    """采纳任务的当前提交及选定版本。已有复核时要求最新结论通过。"""
    task = task_for(state, task_id, ("submitted",))
    submission = task["submissions"][-1]
    check_versions(state, task, submission["versions"])
    results.check_reviews(state, submission["reviews"])
    submission["decision"] = {"status": "accepted", "reason": reason}
    task["status"] = "accepted"
    return submission


@action(group="审核", available=has_submission)
def reject(state, task_id: str, reason: str):
    """退回本次提交并记录原因，允许改版、重提。"""
    task = task_for(state, task_id, ("submitted",))
    task["submissions"][-1]["decision"] = {"status": "rejected", "reason": text(reason)}
    task["status"] = "rejected"
    return task


@action(group="任务", available=lambda state: has_submission(state) or has_editable(state))
def withdraw(state, task_id: str, reason: str):
    """撤销尚未采纳的任务。"""
    task = task_for(state, task_id, (*EDITABLE, "submitted"))
    task.update(status="withdrawn", reason=text(reason))
    return task


@action(group="验收", available=active)
def finish(state, versions: list[str] | None = None):
    """所有任务结案后验收，默认选择全部已采纳版本，至少需要一份已采纳结果。"""
    accepted = []
    outputs = []
    covered = set()
    for task in state["tasks"].values():
        if task["status"] == "withdrawn":
            continue
        if task["status"] != "accepted":
            raise ValueError(f"pending task: {task['task_id']}")
        submission = task["submissions"][-1]
        check_versions(state, task, submission["versions"])
        results.check_reviews(state, submission["reviews"])
        accepted.append(task["task_id"])
        covered.update(submission["criteria"])
        outputs.extend(submission["versions"])
    if not accepted:
        raise ValueError("at least one accepted result is required")
    missing = set(state["criteria"]) - covered
    if missing:
        raise ValueError(f"uncovered criteria: {sorted(missing)}")
    selected = results.selection(state, outputs if versions is None else versions)
    if not set(selected) <= set(outputs):
        raise ValueError("select only accepted versions")
    state["status"] = "complete"
    state["completion"] = {"tasks": accepted, "versions": selected}
    return state["completion"]
