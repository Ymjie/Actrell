"""Break an outcome into tasks, with a separate decision on each submission."""

from ... import collect
from ...atoms import revisions, transitions
from .._shared import results
from . import tasks

name = "delegated-work"
version = "2.0"
used_atoms = (revisions, transitions)
authoring = "每项任务按 tasks.task_flow 流转。提交按任务修订，复核和决定绑定 submission_id。用 tasks.can_finish(state) 判断验收。"
description = "拆分任务、审核并采纳。普通文字任务只需 outcome，独立复核加 independent_review=true。"
instructions = (
    "主 Agent 用 create_task 拆分任务，简单工作优先自行处理，适合分工时把 assignment 返回的单份说明交给成员。"
    "默认以 outcome 验收，仅为具体交付要求设置 criteria。交付版本时 expected 与 publish 名称须一致。"
    "只转发该成员的说明及获准材料，成员只返回结果，禁止访问实例及原始存储，主 Agent 操作实例，收件后用 submit 登记。独立复核启用 independent_review=true，"
    "交给未参与该成果及来源的另一位实际参与者。在原任务上用 review 登记复核，再 accept 采纳或 reject 退回。"
    "验收需要所有任务结案，采纳结果覆盖全部条件和预期成果。"
)


def initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None,
                  expected: list[str] | None = None, independent_review: bool = False):
    return {**results.initial_records(outcome, criteria, constraints, expected),
            "tasks": {}, "submissions": revisions.new(), "reviews": revisions.new(),
            "decisions": {}, "independent_review": independent_review}


def context(state):
    task_summaries = {}
    steps = []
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
    pending = {task.get("next") for task in task_summaries.values()} - {None}
    if not results.active(state):
        steps.append("已验收，用 tasks 或 artifacts 查阅交付记录。")
    elif not pending:
        if not task_summaries:
            steps.append("用 create_task 创建任务，简单目标可只填 title。")
        elif tasks.can_finish(state):
            steps.append("用 finish 验收已采纳的成果。")
        else:
            steps.append("用 create_task 补齐尚未覆盖的条件或预期成果。")
    if pending & {"assign", "execute", "revise"}:
        steps.append("按需用 assignment 取单份任务或退回意见。主 Agent 用 submit 提交结果，多条件时注明覆盖的 criteria。")
        if any(item["expected"] for item in tasks.task_flow.eligible(state, "publish")):
            steps.append("任务指定了成果，先用 publish 登记同名版本，提交时带上 versions。")
    if "review" in pending:
        steps.append("用 assignment 获取当前提交与复核限制，在原任务上用 review 登记复核，需修改时 reject 退回。")
    if "accept" in pending:
        steps.append("核对当前提交，用 accept 采纳或 reject 退回。")
    collaboration = {"instructions": steps}
    if task_summaries and results.active(state):
        collaboration.update(tasks.remaining(state))
    return {
        **results.summary(state), "independent_review": state["independent_review"],
        "tasks": task_summaries, "collaboration": collaboration,
    }


actions = (*collect(tasks), results.artifacts)
