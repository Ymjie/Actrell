"""Record criterion or version support with its observed digests."""

from uuid import uuid4

from ...kernel.errors import PermissionDenied
from ...kernel.values import nonempty
from ...kernel.declarations import names
from ..assembly.batch import row_errors
from . import facts


def normalize(work_item, command, row):
    receipt = row.get("receipt")
    return {
        "criterion": nonempty(row["criterion"]) if row.get("criterion") is not None else None,
        "basis": nonempty(row.get("basis")),
        "refs": names(row.get("refs", []), "refs"),
        "receipt": nonempty(receipt) if receipt is not None else None,
    }


def evidence(work_item, row):
    if row["criterion"] is None:
        if work_item.criteria or not row["refs"]:
            raise ValueError("supply an effective criterion or bind a version when there are no criteria")
    elif row["criterion"] not in work_item.criteria:
        raise ValueError("unknown acceptance criterion")
    if row["receipt"] and work_item.assignment:
        receipt = work_item.ext("delegation")["assignments"].get(row["receipt"])
        if not receipt or receipt["parent"] != work_item.actor.id:
            raise PermissionDenied("receipt outside assignment")
    if work_item.assignment:
        for ref in row["refs"]:
            work_item.artifacts.require(ref)
    if issue := facts.evidence_issue(work_item, row):
        raise ValueError(issue)
    refs = facts.evidence_refs(work_item, row)
    item = {
        **row,
        "digests": {key: work_item.artifacts.require(key)["digest"] for key in refs},
        "actor": work_item.actor.id,
        "stage": work_item.stage["id"],
    }
    for existing in work_item.ext("evidence")["evidence"]:
        if all(existing[k] == value for k, value in item.items()):
            return existing
    item["revision"] = work_item.base_revision + 1
    item["evidence_id"] = "ev-" + uuid4().hex
    work_item.ext("evidence")["evidence"].append(item)
    return item


def register(work_item, call):
    args = call.params
    result = []
    records = work_item.ext("evidence")["evidence"]
    for index, row in enumerate(args["rows"]):
        with row_errors(call.action, index):
            before = len(records)
            item = evidence(work_item, row)
            if len(records) != before:
                work_item.changed("evidence", evidence_id=item["evidence_id"], refs=facts.evidence_refs(work_item, item))
            result.append(item)
    return work_item.response(results=result, reused=False) if args["batch"] else work_item.response(evidence=result[0], reused=False)
