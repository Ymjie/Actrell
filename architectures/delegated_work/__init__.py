"""Break an outcome into tasks, with a separate decision on each submission."""

from ... import collect
from .. import results
from . import api

name = "delegated-work"
version = "1.1"
description = "拆分任务，按提交记录审核并采纳结果。"
instructions = (
    "主 Agent 拆分任务，简单工作可自行处理，适合分工时把 assignment 返回的单份说明交给成员。"
    "主 Agent 收件、登记成果并决定采纳或退回。独立复核须由未参与该成果及来源的另一位实际参与者完成。"
    "验收需要所有任务结案，采纳结果覆盖全部条件和预期成果。"
)


def initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None,
                  expected: list[str] | None = None, independent_review: bool = False):
    return {**results.initial_records(outcome, criteria, constraints, expected),
            "tasks": {}, "independent_review": independent_review}


def context(state):
    tasks = {}
    steps = []
    for key, item in state["tasks"].items():
        summary = {field: item[field] for field in ("title", "status", "owner")}
        if item["status"] == "submitted":
            current = item["submissions"][-1]
            summary["next"] = "review" if results.needs_review(state, current["reviews"]) else "accept"
            if state["independent_review"]:
                summary["contributors"] = api.contributors(state, current)
        elif item["status"] == "rejected":
            summary["next"] = "revise"
        elif item["status"] == "pending":
            summary["next"] = "execute" if item["owner"] else "assign"
        tasks[key] = summary
    pending = {task.get("next") for task in tasks.values()} - {None}
    if not results.active(state):
        steps.append("已验收，用 tasks 或 artifacts 查阅交付记录。")
    elif not pending:
        if api.can_finish(state):
            steps.append("用 finish 验收已采纳的成果。")
        else:
            steps.append("用 create_task 拆分尚未覆盖的目标，指定负责人和预期成果。")
    if pending & {"assign", "execute", "revise"}:
        steps.append("用 assignment 取单份任务或退回意见，按需分工。主 Agent 用 publish 登记文件引用，submit 提交结果。")
    if "review" in pending:
        steps.append("用 assignment 获取当前提交与复核限制，review 登记真实复核，需修改时 reject 退回。")
    if "accept" in pending:
        steps.append("核对当前提交，用 accept 采纳或 reject 退回。")
    return {
        **results.summary(state), "independent_review": state["independent_review"],
        "tasks": tasks, "collaboration": {"instructions": steps},
    }


actions = (*collect(api), results.artifacts)
