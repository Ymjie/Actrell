"""Record criterion or version support with its observed digests."""

from uuid import uuid4

from ....kernel.declarations import names
from ....kernel.values import nonempty
from ....kernel.batch import row_errors


def normalize(work_item, command, row):
    return {
        "criterion": nonempty(row["criterion"]),
        "basis": nonempty(row.get("basis")),
        "refs": names(row.get("refs", []), "refs"),
    }


def evidence(work_item, row):
    if row["criterion"] not in work_item.criteria:
        raise ValueError("unknown acceptance criterion")
    refs = row["refs"]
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
    result["valid"] = all(not work.artifacts.stale(item["refs"]) for item in items)
    return result


def support(work, basis, criterion, refs):
    if not basis:
        if criterion:
            raise ValueError("criterion requires a basis")
        return
    if not criterion and len(work.criteria) != 1:
        raise ValueError("choose the criterion supported by this basis")
    row = {"basis": basis, "criterion": criterion or work.criteria[0], "refs": refs}
    return evidence(work, normalize(work, "evidence", row))
