"""Versioned references and evidence. All inputs are caller-supplied data."""

from typing import Literal

from .. import action

Verdict = Literal["pass", "fail", "uncertain"]


def text(value):
    if not value.strip():
        raise ValueError("expected nonempty text")
    return value.strip()


def distinct(values):
    items = [text(value) for value in values or []]
    if len(set(items)) != len(items):
        raise ValueError("duplicate entries")
    return items


def artifact_name(value):
    value = text(value)
    if "@" in value:
        raise ValueError("artifact names cannot contain @")
    return value


def initial_records(outcome, criteria, constraints, expected):
    return {
        "outcome": text(outcome), "criteria": distinct(criteria) or [text(outcome)],
        "constraints": distinct(constraints), "expected": [artifact_name(v) for v in distinct(expected)],
        "status": "active", "artifacts": {}, "latest": {},
    }


def active(state):
    return state["status"] == "active"


def lineage(state, versions):
    """Resolve all sources and reject replaced versions anywhere in the chain."""
    pending = list(versions)
    seen = set()
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        item = state["artifacts"].get(key)
        if item is None or state["latest"][item["name"]] != key:
            raise ValueError(f"unknown or outdated version: {key}")
        seen.add(key)
        pending.extend(item["sources"])
    return seen


def register(state, name, ref, sources, description, author):
    name = artifact_name(name)
    sources = distinct(sources)
    ancestors = lineage(state, sources)
    if state["latest"].get(name) in ancestors:
        raise ValueError("a replacement cannot invalidate its own sources")
    previous = state["latest"].get(name)
    number = state["artifacts"][previous]["version"] + 1 if previous else 1
    key = f"{name}@{number}"
    item = {
        "version_id": key, "name": name, "version": number, "ref": text(ref),
        "sources": sources, "description": description,
    }
    if author is not None:
        item["author"] = text(author)
    state["artifacts"][key] = item
    state["latest"][name] = key
    return item


@action(group="成果", available=active, examples=[{"name": "orders", "ref": "reports/orders.xlsx"}])
def publish(state, name: str, ref: str, sources: list[str] | None = None,
            description: str = "", author: str | None = None):
    """登记成果引用。同名自动递增版本，sources 填本实例内的来源版本 ID。"""
    return register(state, name, ref, sources, description, author)


@action(group="成果", read_only=True)
def artifacts(state, name: str | None = None):
    """按登记顺序查看成果、版本和来源，可以按名称过滤。"""
    return [item for item in state["artifacts"].values() if name is None or item["name"] == name]


@action(group="验收", available=active)
def evidence(state, basis: str, criterion: str | None = None, versions: list[str] | None = None,
             author: str | None = None):
    """为一项验收条件追加依据。单条件可省略 criterion，同一条件采用最新记录。"""
    if criterion is None and len(state["criteria"]) == 1:
        criterion = state["criteria"][0]
    if criterion not in state["criteria"]:
        raise ValueError("specify an existing criterion")
    versions = distinct(versions)
    lineage(state, versions)
    record = {"id": f"E{len(state['evidence']) + 1}", "criterion": criterion,
              "basis": text(basis), "versions": versions}
    if author is not None:
        record["author"] = text(author)
    state["evidence"].append(record)
    return record


def selection(state, versions):
    versions = distinct(versions) if versions is not None else [
        state["latest"][name] for name in state["expected"] if name in state["latest"]
    ]
    lineage(state, versions)
    names = {state["artifacts"][key]["name"] for key in versions}
    missing = set(state["expected"]) - names
    if missing:
        raise ValueError(f"missing expected artifacts: {sorted(missing)}")
    return versions


def acceptance(state, versions, basis):
    versions = selection(state, versions)
    if basis is not None:
        evidence(state, basis, versions=versions)
    latest = {item["criterion"]: item for item in state["evidence"]}
    missing = set(state["criteria"]) - latest.keys()
    if missing:
        raise ValueError(f"missing evidence: {sorted(missing)}")
    covered = {key for item in latest.values() for key in item["versions"]}
    lineage(state, covered)
    if set(versions) - covered:
        raise ValueError("add evidence for all selected versions")
    return {"versions": versions, "evidence": [item["id"] for item in latest.values()]}


def summary(state):
    return {key: state[key] for key in ("outcome", "status", "criteria", "constraints", "expected", "latest")}


def review_record(state, reviewer, verdict, basis, contributors):
    reviewer = text(reviewer) if reviewer is not None else None
    if state["independent_review"]:
        if reviewer is None or None in contributors:
            raise ValueError("independent review needs named contributors and a named reviewer")
        if reviewer in contributors:
            raise ValueError("reviewer contributed to the result or its sources")
    return {"reviewer": reviewer, "verdict": verdict, "basis": text(basis)}


def needs_review(state, reviews):
    return reviews[-1]["verdict"] != "pass" if reviews else state["independent_review"]


def check_reviews(state, reviews):
    if needs_review(state, reviews):
        raise ValueError("a current passing review is required")
