"""Keep each fact's revisions together and query the latest by default."""

from typing import Literal

from .. import action
from ._values import distinct, text

name = "facts"
version = "1.0"
description = "记录事实、修订历史和待核实的问题。"
authoring = (
    "状态 facts 按标识保存修订列表。questions(state) 返回当前待核实条目。"
    "通过 Part 的 writable 参数限制所有写动作。"
)
instructions = "用 add_fact 登记，status=open 表示待核实。用 questions 查看问题，用 update_fact 更新状态。"

Status = Literal["observed", "open", "resolved"]


def initial_state():
    return {"facts": {}}


def context(state):
    return {"count": len(state["facts"]), "questions": [row["fact_id"] for row in questions(state)]}


@action(group="事实", examples=[{"title": "税率待核对", "status": "open"}])
def add_fact(state, title: str, summary: str = "", status: Status = "observed",
             tags: list[str] | None = None, author: str | None = None):
    """登记事实，status 为 open 时列入待核对问题。"""
    key = f"F{len(state['facts']) + 1}"
    entry = {
        "fact_id": key, "revision": 1, "title": text(title), "summary": summary,
        "status": status, "tags": distinct(tags), "author": author,
    }
    state["facts"][key] = [entry]
    return entry


def update_example(state):
    opened = questions(state)
    key = opened[0]["fact_id"] if opened else next(iter(state["facts"]))
    return [{"fact_id": key, "summary": "最新核对结果", "status": "resolved"}]


@action(group="事实", available=lambda state: bool(state["facts"]), examples=update_example)
def update_fact(state, fact_id: str, title: str | None = None, summary: str | None = None,
                status: Status | None = None, tags: list[str] | None = None, author: str | None = None):
    """在现有事实上追加修订，保留先前版本及各次署名。"""
    history = state["facts"].get(fact_id)
    if not history:
        raise ValueError("unknown fact")
    if all(value is None for value in (title, summary, status, tags)):
        raise ValueError("provide a change")
    entry = {**history[-1], "revision": len(history) + 1, "author": author}
    if title is not None:
        entry["title"] = text(title)
    if summary is not None:
        entry["summary"] = summary
    if status is not None:
        entry["status"] = status
    if tags is not None:
        entry["tags"] = distinct(tags)
    history.append(entry)
    return entry


@action(group="事实", read_only=True)
def facts(state, fact_id: str | None = None, tag: str | None = None, query: str | None = None,
          history: bool = False):
    """按标识、标签或关键词搜索，可选择包含历史记录。"""
    rows = []
    for key, entries in state["facts"].items():
        if fact_id is not None and key != fact_id:
            continue
        for entry in entries if history else entries[-1:]:
            if tag and tag not in entry["tags"]:
                continue
            if query and query.casefold() not in (entry["title"] + " " + entry["summary"]).casefold():
                continue
            rows.append(entry)
    return rows


@action(group="事实", read_only=True)
def questions(state):
    """查看最新状态为 open 的问题。"""
    return [history[-1] for history in state["facts"].values() if history[-1]["status"] == "open"]
