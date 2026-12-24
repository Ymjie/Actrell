"""Validity and scope of recorded handoffs, evidence and pending work."""


def accepted_refs(work, key):
    record = work.data["assignments"].get(key)
    if not record or record["status"] != "returned":
        return ()
    return tuple(
        ref for ref in record["reply"]["artifacts"]
        if work.artifacts.received(work.artifacts.items[ref]) and not work.artifacts.stale([ref])
    )


def receipt_inputs(work, record):
    key = record.get("reply", {}).get("reply_id")
    if key:
        return work.data["replies"][key]["inputs"]
    return work.artifacts.active_inputs(record)


def accepted_receipt(work, key):
    record = work.data["assignments"].get(key)
    if not record or record["status"] != "returned" or record["reply"]["verdict"] != "accepted":
        return False
    if record["reply"]["artifacts"]:
        return bool(accepted_refs(work, key))
    return not work.artifacts.stale(receipt_inputs(work, record))


def accepted(work):
    return {key for key in work.data["assignments"] if accepted_receipt(work, key)}


def evidence_refs(work, item):
    if item["refs"] or not item["receipt"]:
        return item["refs"]
    return list(work.data["assignments"][item["receipt"]]["reply"]["artifacts"])


def evidence_issue(work, item):
    if not item:
        return "unknown evidence"
    key = item["receipt"]
    if key:
        if not accepted_receipt(work, key):
            return f"missing current accepted receipt: {key}"
        record = work.data["assignments"][key]
        outputs = record["reply"]["artifacts"]
        if outputs and not set(item["refs"]) <= outputs.keys():
            return f"versions outside receipt: {key}"
    refs = evidence_refs(work, item)
    if issue := work.artifacts.issue(refs):
        return issue
    for ref in refs:
        artifact = work.artifacts.items[ref]
        if not work.artifacts.received(artifact):
            return f"unaccepted version: {ref}"
        if not work.artifacts.in_stage(artifact):
            return f"not carried into this stage: {ref}"
    return None


def diagnostics(work):
    assignments = work.data["assignments"]
    issues = {}
    for ref in work.artifacts.latest.values():
        if issue := work.artifacts.issue([ref]):
            issues[ref] = issue
    return {
        "pending_assignments": {
            key: item.get("session_id") for key, item in assignments.items()
            if item["status"] in ("prepared", "bound")
        },
        "pending_host_cleanup": {
            key: item.get("session_id") for key, item in assignments.items()
            if item.get("host_cleanup") == "pending"
        },
        "pending_deliveries": [
            key for key, item in work.data["deliveries"].items() if item["status"] == "pending"
        ],
        "stale": list(issues),
        "version_issues": issues,
    }
