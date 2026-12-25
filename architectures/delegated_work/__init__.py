"""Break an outcome into tasks, with a separate decision on each submission."""

from ... import collect
from .. import results
from . import api

name = "delegated-work"
version = "1.0"
description = "拆分任务，按提交记录审核并采纳结果。"
instructions = (
    "用 create_task 定义任务和预期成果，publish 登记版本，submit 提交结论及其版本。"
    "按需 review，accept 采纳或 reject 退回，withdraw 撤销。所有任务处理完后用 finish 验收。"
)


def initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None,
                  expected: list[str] | None = None, independent_review: bool = False):
    return {**results.initial_records(outcome, criteria, constraints, expected),
            "tasks": {}, "independent_review": independent_review}


def context(state):
    return {
        **results.summary(state), "independent_review": state["independent_review"],
        "tasks": {key: {"title": item["title"], "status": item["status"], "owner": item["owner"]}
                  for key, item in state["tasks"].items()},
    }


actions = (*collect(api), results.artifacts)
