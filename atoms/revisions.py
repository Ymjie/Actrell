"""Append-only object revisions with exact, transitively checked dependencies."""

from collections.abc import Iterable
from typing import Any

from ..kernel.values import plain

name = "revisions"
version = "1.0"
description = "按对象追加修订，保留历史，跟踪确切来源和传递失效。"
state_contract = "latest 将对象键映射到最新修订 ID，records 按 ID 保存记录。记录含 id、key、number、value、metadata、sources。"
guarantees = "每个对象独立递增。有来源关系的对象放在同一分区，用不同的对象键区分。来源 ID 必须对应本分区中的有效修订。禁止更新导致自身来源失效。读取和写入都隔离可变数据。"
examples = [
    "book = revisions.new()\nspec = revisions.add(book, 'spec', 'v1')\ndraft = revisions.add(book, 'design', 'file', sources=[spec['id']])\nrevisions.add(book, 'spec', 'v2')\nassert not revisions.valid(book, draft['id'])",
    "log = revisions.new()\nrevisions.add(log, 'sample', 15, metadata={'unit': 'kg'})\nassert revisions.current(log, 'sample')['value'] == 15",
]


def new() -> dict:
    """创建独立的修订分区。"""
    return {"latest": {}, "records": {}}


def get(state: dict, revision_id: str) -> dict:
    """按修订 ID 读取记录副本，可读取过期记录。未知 ID 抛出 ValueError。"""
    if revision_id not in state["records"]:
        raise ValueError(f"unknown revision: {revision_id}")
    return plain(state["records"][revision_id])


def current(state: dict, key: str) -> dict | None:
    """返回对象最近一条记录或 None。来源有效性另用 valid 检查。"""
    head = state["latest"].get(key)
    return get(state, head) if head else None


def history(state: dict, key: str | None = None) -> list[dict]:
    """按追加顺序返回全部记录或一个对象的修订。"""
    if key is None:
        return [plain(row) for row in state["records"].values()]
    head = state["latest"].get(key)
    if not head:
        return []
    count = state["records"][head]["number"]
    return [get(state, f"{key}@{number}") for number in range(1, count + 1)]


def lineage(state: dict, revision_ids: Iterable[str]) -> list[str]:
    """返回给定修订及其所有来源的去重 ID。遇到未知或已被替换的修订抛出 ValueError。"""
    if isinstance(revision_ids, str):
        raise ValueError("expected a sequence of revision IDs")
    pending = list(revision_ids)
    seen = {}
    while pending:
        identifier = pending.pop()
        if not isinstance(identifier, str):
            raise ValueError("expected a revision ID")
        if identifier in seen:
            continue
        row = state["records"].get(identifier)
        if row is None or state["latest"][row["key"]] != identifier:
            raise ValueError(f"unknown or outdated revision in this partition: {identifier}")
        seen[identifier] = None
        pending.extend(row["sources"])
    return list(seen)


def valid(state: dict, revision_id: str) -> bool:
    """仅当该修订和全部来源都是对应对象的最新修订时返回 True。"""
    try:
        lineage(state, [revision_id])
    except ValueError:
        return False
    return True


def add(state: dict, key: str, value: Any, *, sources: Iterable[str] = (), metadata: dict | None = None) -> dict:
    """追加 JSON 值，返回新记录副本。sources 填本分区的修订 ID 列表。"""
    if not isinstance(key, str) or not key.strip():
        raise ValueError("expected a nonempty object key")
    if metadata is not None and not isinstance(metadata, dict):
        raise ValueError("expected metadata object")
    if isinstance(sources, str):
        raise ValueError("expected a sequence of revision IDs")
    sources = list(sources)
    ancestors = lineage(state, sources)
    previous = state["latest"].get(key)
    if previous in ancestors:
        raise ValueError("a replacement cannot invalidate its own sources")
    number = state["records"][previous]["number"] + 1 if previous else 1
    identifier = f"{key}@{number}"
    row = {"id": identifier, "key": key, "number": number, "value": plain(value),
           "metadata": plain(metadata or {}), "sources": list(dict.fromkeys(sources))}
    state["records"][identifier] = row
    state["latest"][key] = identifier
    return plain(row)
