"""Record criterion or version support with its observed digests."""

from uuid import uuid4

from ....kernel.declarations import names
from ....kernel.errors import PermissionDenied
from ....kernel.values import nonempty
from . import facts
from ....kernel.batch import row_errors


def normalize(work_item, command, row):
    receipt = row.get("receipt")
    return {
        "criterion": nonempty(row["criterion"]),
        "basis": nonempty(row.get("basis")),
        "refs": names(row.get("refs", []), "refs"),
        "receipt": nonempty(receipt) if receipt is not None else None,
    }


def evidence(work_item, row):
    if row["criterion"] not in work_item.criteria:
        raise ValueError("unknown acceptance criterion")
    if row["receipt"] and work_item.assignment:
        receipt = work_item.state["assignments"].get(row["receipt"])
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
    }
    for existing in work_item.state["evidence"]:
        if all(existing[k] == value for k, value in item.items()):
            return existing
    item["revision"] = work_item.base_revision + 1
    item["evidence_id"] = "ev-" + uuid4().hex
    work_item.state["evidence"].append(item)
    work_item.changed("evidence", evidence_id=item["evidence_id"], refs=refs)
    return item


def register(work_item, call):
    args = call.params
    result = []
    for index, row in enumerate(args["rows"]):
        with row_errors(call.action, index):
            result.append(evidence(work_item, row))
    return work_item.response(results=result, reused=False) if args["batch"] else work_item.response(evidence=result[0], reused=False)


def replay(work, call, result):
    items = result.get("results") or [result["evidence"]]
    result["valid"] = all(not facts.evidence_issue(work, item) for item in items)
    return result


def support(work, basis, criterion, refs, receipt=None):
    if not basis:
        if criterion:
            raise ValueError("criterion requires a basis")
        return
    if not criterion and len(work.criteria) != 1:
        raise ValueError("choose the criterion supported by this basis")
    row = {"basis": basis, "criterion": criterion or work.criteria[0], "refs": refs, "receipt": receipt}
    return evidence(work, normalize(work, "evidence", row))
