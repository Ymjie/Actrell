"""Shared work goals, artifact references and evidence policies."""

from .... import action
from ....atoms import revisions, transitions
from .values import distinct, text


def artifact_name(value):
    value = text(value)
    if "@" in value:
        raise ValueError("artifact names cannot contain @")
    return value


def initial_records(outcome, criteria, constraints, expected):
    return {
        **transitions.new("active"), "outcome": text(outcome), "criteria": distinct(criteria) or [text(outcome)],
        "constraints": distinct(constraints), "expected": [artifact_name(v) for v in distinct(expected)],
        "artifacts": revisions.new(),
    }


def active(state):
    return state["status"] == "active"


def summary(state):
    fields = ("outcome", "status", "criteria", "constraints", "expected")
    return {**{field: state[field] for field in fields}, "latest": state["artifacts"]["latest"]}


def _artifact(row):
    return {"version_id": row["id"], "name": row["key"], "version": row["number"],
            "ref": row["value"], "sources": row["sources"], **row["metadata"]}


def artifact(state, key):
    return _artifact(revisions.get(state["artifacts"], key))


def register(state, name, ref, sources, description, author, **metadata):
    if author is not None:
        metadata["author"] = text(author)
    row = revisions.add(state["artifacts"], artifact_name(name), text(ref), sources=distinct(sources),
                        metadata={"description": description, **metadata})
    return _artifact(row)


@action(group="成果", available=active, examples=[{"name": "orders", "ref": "reports/orders.xlsx"}])
def publish(state, name: str, ref: str, sources: list[str] | None = None,
            description: str = "", author: str | None = None):
    """登记成果引用。同名自动递增版本，sources 填本实例内的来源版本 ID。"""
    return register(state, name, ref, sources, description, author)


@action(group="成果", read_only=True)
def artifacts(state, name: str | None = None):
    """按登记顺序查看成果、版本和来源，可以按名称过滤。"""
    return [_artifact(row) for row in revisions.history(state["artifacts"], name)]


@action(group="验收", available=active)
def evidence(state, basis: str, criterion: str | None = None, versions: list[str] | None = None,
             author: str | None = None):
    """为一项验收条件追加依据。单条件可省略 criterion，同一条件采用最新记录。"""
    if criterion is None and len(state["criteria"]) == 1:
        criterion = state["criteria"][0]
    if criterion not in state["criteria"]:
        raise ValueError("specify an existing criterion")
    versions = distinct(versions)
    revisions.lineage(state["artifacts"], versions)
    book = state["evidence"]
    record = {"id": f"E{len(book['records']) + 1}", "criterion": criterion,
              "basis": text(basis), "versions": versions}
    if author is not None:
        record["author"] = text(author)
    revisions.add(book, criterion, record)
    return record


def latest_evidence(state):
    book = state["evidence"]
    return {key: revisions.current(book, key)["value"] for key in book["latest"]}


def selection(state, versions):
    book = state["artifacts"]
    if versions is None:
        versions = [book["latest"][name] for name in state["expected"] if name in book["latest"]]
    versions = distinct(versions)
    revisions.lineage(book, versions)
    missing = set(state["expected"]) - {revisions.get(book, key)["key"] for key in versions}
    if missing:
        raise ValueError(f"missing expected artifacts: {sorted(missing)}")
    return versions


def acceptance(state, versions, basis):
    versions = selection(state, versions)
    if basis is not None:
        evidence(state, basis, versions=versions)
    latest = latest_evidence(state)
    missing = set(state["criteria"]) - latest.keys()
    if missing:
        raise ValueError(f"missing evidence: {sorted(missing)}")
    covered = {key for item in latest.values() for key in item["versions"]}
    revisions.lineage(state["artifacts"], covered)
    if set(versions) - covered:
        raise ValueError("add evidence for all selected versions")
    return {"versions": versions, "evidence": [item["id"] for item in latest.values()]}
