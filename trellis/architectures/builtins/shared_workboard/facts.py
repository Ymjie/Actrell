"""Keep each fact's revisions together and query the latest by default."""

from typing import Literal

from .... import action
from ....atoms import revisions
from ..support.values import distinct, text
from ..support.results import active

Status = Literal["observed", "open", "resolved"]


def _entry(row):
    return {"fact_id": row["key"], "revision": row["number"], **row["value"]}


@action(group="事实", available=active, examples=[{"title": "税率待核对", "status": "open"}])
def add_fact(state, title: str, summary: str = "", status: Status = "observed",
             tags: list[str] | None = None, author: str | None = None):
    """登记事实，status 为 open 时列入待核对问题。"""
    key = f"F{len(state['facts']['latest']) + 1}"
    entry = {
        "title": text(title), "summary": summary,
        "status": status, "tags": distinct(tags), "author": author,
    }
    return _entry(revisions.add(state["facts"], key, entry))


def update_example(state):
    opened = questions(state)
    key = opened[0]["fact_id"] if opened else next(iter(state["facts"]["latest"]))
    return [{"fact_id": key, "summary": "最新核对结果", "status": "resolved"}]


@action(group="事实", available=lambda state: active(state) and bool(state["facts"]["latest"]), examples=update_example)
def update_fact(state, fact_id: str, title: str | None = None, summary: str | None = None,
                status: Status | None = None, tags: list[str] | None = None, author: str | None = None):
    """在现有事实上追加修订，保留先前版本及各次署名。"""
    current = revisions.current(state["facts"], fact_id)
    if not current:
        raise ValueError("unknown fact")
    if all(value is None for value in (title, summary, status, tags)):
        raise ValueError("provide a change")
    entry = {**current["value"], "author": author}
    if title is not None:
        entry["title"] = text(title)
    if summary is not None:
        entry["summary"] = summary
    if status is not None:
        entry["status"] = status
    if tags is not None:
        entry["tags"] = distinct(tags)
    return _entry(revisions.add(state["facts"], fact_id, entry))


@action(group="事实", read_only=True)
def facts(state, fact_id: str | None = None, tag: str | None = None, query: str | None = None,
          history: bool = False):
    """按标识、标签或关键词搜索，可选择包含历史记录。"""
    book = state["facts"]
    if history:
        records = revisions.history(book, fact_id)
    else:
        records = [revisions.current(book, key) for key in book["latest"] if fact_id is None or key == fact_id]
    rows = []
    for record in records:
        entry = _entry(record)
        if tag and tag not in entry["tags"]:
            continue
        if query and query.casefold() not in (entry["title"] + " " + entry["summary"]).casefold():
            continue
        rows.append(entry)
    return rows


@action(group="事实", read_only=True)
def questions(state):
    """查看最新状态为 open 的问题。"""
    return [entry for entry in facts(state) if entry["status"] == "open"]
