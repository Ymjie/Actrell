"""Submissions bind text, selected versions and decisions to one logical task."""

from ... import action
from ...atoms import revisions, transitions
from .._values import distinct, text
from .. import results, reviews
from ..results import active
from ..reviews import Verdict


def _submission(state, row):
    key = row["id"]
    item = {**row["value"], "submission_id": key, "attempt": row["number"],
            "reviews": [r["value"] for r in revisions.history(state["reviews"], key)]}
    if key in state["decisions"]:
        item["decision"] = state["decisions"][key]
    return item


def current(state, task_id):
    return _submission(state, revisions.current(state["submissions"], task_id))


def task_flow(state):
    def approved(task):
        key = state["submissions"]["latest"][task["task_id"]]
        return not reviews.needed(state, key)

    return {
        "pending": {"submit": "submitted", "withdraw": "withdrawn", "publish": "pending", "assignment": "pending"},
        "rejected": {"submit": "submitted", "withdraw": "withdrawn", "publish": "rejected", "assignment": "rejected"},
        "submitted": {"accept": ("accepted", approved), "reject": "rejected", "withdraw": "withdrawn",
                      "review": "submitted", "assignment": "submitted"},
    }


def eligible(state, event):
    rules = task_flow(state)
    return (task for task in state["tasks"].values() if transitions.can(task, rules, event))


def has_task(event):
    def available(state):
        return active(state) and any(eligible(state, event))

    return available


def remaining(state):
    accepted = [current(state, key) for key, task in state["tasks"].items() if task["status"] == "accepted"]
    covered = {criterion for sub in accepted for criterion in sub["criteria"]}
    outputs = {key for sub in accepted for key in sub["versions"]}
    return {
        "uncovered_criteria": [c for c in state["criteria"] if c not in covered],
        "outstanding_outputs": [name for name in state["expected"] if state["artifacts"]["latest"].get(name) not in outputs],
    }


def covered(state):
    return not any(eligible(state, "assignment")) and not any(remaining(state).values())


FLOW = {"active": {"finish": ("complete", covered)}}


def can_finish(state):
    return transitions.can(state, FLOW, "finish")


def example_for(event, **params):
    def example(state):
        task = next(eligible(state, event))
        return [{"task_id": task["task_id"], **params}]

    return example


def task_for(state, task_id, event):
    task = state["tasks"].get(task_id)
    if not task or not transitions.can(task, task_flow(state), event):
        raise ValueError(f"cannot {event} task {task_id}")
    return task


@action(group="任务", available=active, examples=[{"title": "核对订单"}])
def create_task(state, title: str, question: str = "", responsibility: str = "",
                owner: str | None = None, expected: list[str] | None = None):
    """登记任务及可选负责人。文字结果只需标题，需交付版本时才指定 expected。"""
    key = f"T{len(state['tasks']) + 1}"
    task = {
        "task_id": key, "title": text(title), "question": question, "responsibility": responsibility,
        "owner": text(owner) if owner is not None else None,
        "expected": [results.artifact_name(name) for name in distinct(expected)],
        **transitions.new("pending"),
    }
    state["tasks"][key] = task
    return {**task, "submissions": []}


@action(group="任务", read_only=True)
def tasks(state, task_id: str | None = None):
    """查看任务、历次提交、复核和采纳决定。"""
    def details(task):
        rows = revisions.history(state["submissions"], task["task_id"])
        return {**task, "submissions": [_submission(state, row) for row in rows]}

    if task_id is None:
        return [details(task) for task in state["tasks"].values()]
    if task_id not in state["tasks"]:
        raise ValueError("unknown task")
    return details(state["tasks"][task_id])


@action(group="任务", read_only=True, available=has_task("assignment"), examples=example_for("assignment"))
def assignment(state, task_id: str):
    """取可单独转交的执行、修改或复核说明。主 Agent 负责登记成员回复。"""
    task = task_for(state, task_id, "assignment")
    brief = {key: task[key] for key in ("task_id", "title", "question", "responsibility", "expected")}
    brief.update({key: state[key] for key in ("outcome", "constraints", "criteria")})
    if task["status"] == "submitted":
        submission = current(state, task_id)
        brief["submission"] = {key: submission[key] for key in ("attempt", "result", "basis", "criteria", "versions")}
        brief["references"] = {key: results.artifact(state, key)["ref"] for key in submission["versions"]}
        brief["contributors"] = contributors(state, submission)
        brief["independent_review"] = state["independent_review"]
        brief["instructions"] = "核对当前提交和关联成果，返回 pass、fail 或 uncertain 及依据。"
        if state["independent_review"]:
            brief["instructions"] += "复核人须为贡献者以外的另一位实际参与者。"
    else:
        brief["owner"] = task["owner"]
        brief["instructions"] = "返回结论、依据和覆盖的验收条件。"
        if task["expected"]:
            brief["instructions"] += "附上指定成果的名称和引用。"
        if task["status"] == "rejected":
            last = current(state, task_id)
            brief["revision"] = {"reason": last["decision"]["reason"], "result": last["result"],
                                 "versions": last["versions"]}
    brief["instructions"] += "只使用获准材料，只向主 Agent 回复，禁止访问实例及原始存储。"
    return brief


def publish_example(state):
    task = next(eligible(state, "publish"))
    name = task["expected"][0] if task["expected"] else "report"
    return [{"task_id": task["task_id"], "name": name, "ref": "成果路径或链接"}]


@action(group="成果", available=has_task("publish"), examples=publish_example)
def publish(state, task_id: str, name: str, ref: str, sources: list[str] | None = None,
            description: str = "", author: str | None = None):
    """为待提交任务登记成果。跨任务来源须选用已采纳的版本。"""
    task_for(state, task_id, "publish")
    previous = state["artifacts"]["latest"].get(results.artifact_name(name))
    if previous:
        owner = results.artifact(state, previous)["task_id"]
        if owner != task_id and state["tasks"][owner]["status"] != "withdrawn":
            raise ValueError("another task owns this artifact name")
    item = results.register(state, name, ref, sources, description, author, task_id=task_id)
    for key in item["sources"]:
        source = results.artifact(state, key)["task_id"]
        if source != task_id:
            if state["tasks"][source]["status"] != "accepted" or key not in current(state, source)["versions"]:
                raise ValueError(f"source outside accepted submission: {key}")
    return item


def check_versions(state, task, versions):
    revisions.lineage(state["artifacts"], versions)
    names = set()
    for key in versions:
        item = results.artifact(state, key)
        if item["task_id"] != task["task_id"]:
            raise ValueError(f"version belongs to another task: {key}")
        names.add(item["name"])
    missing = set(task["expected"]) - names
    if missing:
        raise ValueError(f"missing task outputs: {sorted(missing)}")


def submit_example(state):
    for task in eligible(state, "submit"):
        versions = [state["artifacts"]["latest"].get(name) for name in task["expected"]]
        if all(key and results.artifact(state, key)["task_id"] == task["task_id"] for key in versions):
            criteria = remaining(state)["uncovered_criteria"] or state["criteria"]
            return [{"task_id": task["task_id"], "result": "成员结论", "basis": "核对依据", "versions": versions,
                     "submitter": task["owner"] or "实际提交人", "criteria": criteria[:1]}]
    return []


@action(group="任务", available=has_task("submit"), examples=submit_example)
def submit(state, task_id: str, result: str, versions: list[str] | None = None,
           submitter: str | None = None, basis: str = "", criteria: list[str] | None = None):
    """主 Agent 登记结果和选定版本。submitter 默认采用负责人，改派时填写实际提交人。多项条件用 criteria 声明覆盖范围。"""
    task = task_for(state, task_id, "submit")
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
        "task_id": task_id, "result": text(result),
        "submitter": submitter, "basis": basis, "criteria": covered, "versions": versions,
    }
    row = revisions.add(state["submissions"], task_id, submission)
    transitions.apply(task, task_flow(state), "submit")
    return _submission(state, row)


def contributors(state, submission):
    people = {submission["submitter"]}
    for key in revisions.lineage(state["artifacts"], submission["versions"]):
        item = results.artifact(state, key)
        upstream = current(state, item["task_id"])["submitter"]
        people.update((upstream, item.get("author")))
    return sorted(people - {None})


@action(group="审核", available=has_task("review"),
        examples=example_for("review", verdict="uncertain", reviewer="实际复核人", basis="复核依据"))
def review(state, task_id: str, verdict: Verdict, basis: str, reviewer: str | None = None):
    """复核当前提交。开启独立复核时，复核人须独立于提交人、成果及上游作者。"""
    task_for(state, task_id, "review")
    submission = current(state, task_id)
    return reviews.record(state, submission["submission_id"], reviewer, verdict, basis,
                          contributors(state, submission))


@action(group="审核", available=has_task("accept"), examples=example_for("accept"))
def accept(state, task_id: str, reason: str = ""):
    """采纳任务的当前提交及选定版本。已有复核时要求最新结论通过。"""
    task = task_for(state, task_id, "accept")
    submission = current(state, task_id)
    check_versions(state, task, submission["versions"])
    transitions.apply(task, task_flow(state), "accept")
    state["decisions"][submission["submission_id"]] = {"status": task["status"], "reason": reason}
    return current(state, task_id)


@action(group="审核", available=has_task("reject"), examples=example_for("reject", reason="需修正的具体问题"))
def reject(state, task_id: str, reason: str):
    """退回本次提交并记录原因，允许改版、重提。"""
    task = task_for(state, task_id, "reject")
    transitions.apply(task, task_flow(state), "reject")
    key = state["submissions"]["latest"][task_id]
    state["decisions"][key] = {"status": task["status"], "reason": text(reason)}
    return tasks(state, task_id)


@action(group="任务", available=has_task("withdraw"), examples=example_for("withdraw", reason="撤销原因"))
def withdraw(state, task_id: str, reason: str):
    """撤销尚未采纳的任务。"""
    task = task_for(state, task_id, "withdraw")
    transitions.apply(task, task_flow(state), "withdraw")
    task["reason"] = text(reason)
    return tasks(state, task_id)


@action(group="验收", available=can_finish)
def finish(state, versions: list[str] | None = None):
    """所有任务结案后验收，默认选择全部已采纳版本，至少需要一份已采纳结果。"""
    accepted = [key for key, task in state["tasks"].items() if task["status"] == "accepted"]
    outputs = [version for key in accepted for version in current(state, key)["versions"]]
    selected = results.selection(state, outputs if versions is None else versions)
    if not set(selected) <= set(outputs):
        raise ValueError("select only accepted versions")
    transitions.apply(state, FLOW, "finish")
    state["completion"] = {"tasks": accepted, "versions": selected}
    return state["completion"]
