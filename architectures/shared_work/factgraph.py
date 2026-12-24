"""Append-only shared observations. Attribution comes from the authenticated actor."""

import re
from collections.abc import Mapping

from ...kernel import InvalidRequest, PermissionDenied


def require_access(work, action):
    if work.assignment and not work.assignment["output_dir"]:
        raise PermissionDenied("read-only assignment")


def read(work, call):
    return work.response(stage=work.stage["id"], result=search(work, call.action, call.params))


def write(work, call):
    result = revise(work, call.action, call.params)
    work.state["facts"].extend(result)
    return work.record(call.action, result)


OPEN = {"blocked", "candidate", "deferred", "open", "partial", "unknown", "unresolved"}
FIELDS = {"title", "summary", "type", "status", "tags", "data", "evidence", "artifacts"}


def revise(work, action, params):
    records = work.state.get("facts", ())
    latest = {row["id"]: row for row in records}
    data = params["data"]
    payloads = data if isinstance(data, list) else (data,)
    if not payloads:
        raise ValueError("supply at least one fact")
    result = []
    for index, payload in enumerate(payloads):
        if not isinstance(payload, Mapping) or payload.keys() - FIELDS - {"id"}:
            raise ValueError("expected a fact object with declared fields")
        key = payload.get("id", f"fact-{work.base_revision + 1}-{index}")
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{2,96}", key):
            raise ValueError("invalid fact ID")
        if action == "add-fact":
            if key in latest:
                raise ValueError(f"fact already exists: {key}")
            row = {"id": key, "type": "evidence", "summary": "", "status": "observed", "revision": 0,
                   "tags": [], "artifacts": [], "data": {}, "evidence": [], "created_revision": work.base_revision + 1}
        else:
            if key not in latest or not (payload.keys() & FIELDS):
                raise ValueError("update requires an existing ID and changes")
            row = latest[key]
        row = {**row, **payload, "source_agent": work.actor.id,
               "revision": row["revision"] + 1, "work_revision": work.base_revision + 1}
        for field in ("title", "type", "status"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"expected a nonempty {field}")
        if not isinstance(row["data"], Mapping) or not isinstance(row["summary"], str):
            raise InvalidRequest("expected object data and text summary", field="data")
        for field in ("tags", "artifacts", "evidence"):
            values = row[field]
            if not isinstance(values, list) or any(not isinstance(v, str) and not (
                field == "evidence" and isinstance(v, Mapping)
            ) for v in values):
                raise ValueError(f"invalid {field} list")
        latest[key] = row
        result.append(row)
    return result


def is_question(row):
    status = row["status"].casefold()
    if status in ("resolved", "closed", "done"):
        return False
    return (status in OPEN or row["type"].casefold() in {"open_question", "unresolved", "discrepancy"}
            or "open_question" in row["tags"])


def search(work, action, params):
    records = work.state.get("facts", ())
    if not params.get("history"):
        records = list({row["id"]: row for row in records}.values())
    if action == "questions":
        return [row for row in records if is_question(row)]
    if params["limit"] is not None and params["limit"] < 0:
        raise ValueError("limit must be nonnegative")
    result = []
    for row in records:
        if any(params[key] and row[key] != params[key]
               for key in ("id", "type", "status", "source_agent")):
            continue
        if not set(params["tag"]).issubset(row["tags"]):
            continue
        if params["query"] and params["query"].casefold() not in str(dict(row)).casefold():
            continue
        result.append(row)
    return result[:params["limit"]]
