"""Versioned delivery candidates for the optional team module."""

from ..kernel.errors import issue
from .definition import NAMES, TEXT, ensure
from .ledger import ACTIVE, record

SCHEMA = {"results": {**NAMES, "minItems": 1, "uniqueItems": True}, "rationale": TEXT}


def candidate(flow, data):
    previous = flow.doc["delivery"]
    version = previous["version"] if previous else 0
    ensure(data.get("version", 0) == version, "version", "delivery version conflict",
           "revision_conflict", code="delivery.version", ref="delivery", intent="delivery",
           current=version, actual=data.get("version"))
    ensure(data["rationale"].strip(), "rationale", "required", code="field.required")
    for ref in data["results"]:
        ensure(flow.current(ref, {}), "results", "stale reference", "stale_reference",
               code="reference.stale", ref=ref)
    refs = data["results"]
    row = {"results": refs, "rationale": data["rationale"], "participant": data["participant"],
           "version": version + 1, "valid": True}
    flow.doc["delivery"] = row
    flow.state["final"] = refs[0] if len(refs) == 1 else None
    return "delivery", previous, row


def fixed(flow, work, result):
    previous = flow.doc["delivery"]
    request = {"participant": result["author"], "results": [result["result_id"]], "basis": work["materials"],
               "rationale": work["objective"], "version": previous["version"] if previous else 0}
    name, before, row = candidate(flow, request)
    record(flow.doc, "delivery", name, before, row, request)


def invalidate(flow, reason):
    row = flow.doc["delivery"]
    if not row or not row["valid"]:
        return
    request = {"participant": "kernel", "reason": reason, "basis": row["results"]}
    updated = dict(row, valid=False, invalidated=reason, version=row["version"] + 1)
    flow.doc["delivery"] = updated
    flow.state["final"] = None
    record(flow.doc, "delivery", "delivery", row, updated, request)


def optional(flow, work):
    return work["kind"] in flow.end.get("optional", [])


def seal(flow):
    for work in flow.works.values():
        if work["status"] in ACTIVE and optional(flow, work):
            flow.ledger.move(work, "cancelled")
            work["disposition"] = {"reason": issue("work.optional"), "participant": "kernel"}
    row = flow.doc["delivery"]
    return {"results": row["results"], "rationale": row["rationale"]}
