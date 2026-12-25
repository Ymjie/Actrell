"""Keep each fact's revisions together and query the latest by default."""

from typing import Literal

from ... import action
from ..results import active, distinct, text

Status = Literal["observed", "open", "resolved"]


@action(group="事实", available=active, examples=[{"title": "税率待核对", "status": "open"}])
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


@action(group="事实", available=lambda state: active(state) and bool(state["facts"]), examples=update_example)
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
