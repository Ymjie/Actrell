"""Validity and scope of recorded handoffs, evidence and pending work."""


def accepted_refs(work, key):
    record = work.ext("delegation")["assignments"].get(key)
    if not record or record["status"] != "returned" or "provenance" not in work.uses:
        return ()
    return tuple(
        ref for ref in record["reply"]["artifacts"]
        if work.artifacts.received(work.artifacts.items[ref]) and not work.artifacts.stale([ref])
    )


def receipt_inputs(work, record):
    key = record.get("reply", {}).get("reply_id")
    if key:
        return work.ext("delegation")["replies"][key]["inputs"]
    return work.artifacts.active_inputs(record)


def accepted_receipt(work, key):
    record = work.ext("delegation")["assignments"].get(key)
    if not record or record["status"] != "returned" or record["reply"]["verdict"] != "accepted":
        return False
    if record["reply"]["artifacts"]:
        return bool(accepted_refs(work, key))
    return not work.artifacts.stale(receipt_inputs(work, record))


def evidence_refs(work, item):
    if item["refs"] or not item["receipt"]:
        return item["refs"]
    return list(work.ext("delegation")["assignments"][item["receipt"]]["reply"]["artifacts"])


def evidence_issue(work, item):
    if not item:
        return "unknown evidence"
    key = item["receipt"]
    if key:
        if not accepted_receipt(work, key):
            return f"missing current accepted receipt: {key}"
        record = work.ext("delegation")["assignments"][key]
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


def bound_progress(work, assignment, info):
    if not info["reply_ids"]:
        return "published" if info["published_refs"] else "running"
    if assignment["outputs"]:
        ready = set()
        for ref in info["published_refs"]:
            item = work.artifacts.items[ref]
            if not work.artifacts.stale([ref]):
                ready.add((item["name"], item["format"]))
        missing = [spec["name"] for spec in assignment["outputs"] if (spec["name"], spec["format"]) not in ready]
        if missing:
            info["missing_outputs"] = missing
            return "replied"
    return "awaiting-handoff"


def returned_progress(work, key, decision, info):
    info["selected_reply_id"] = decision.get("reply_id")
    info["accepted_refs"] = list(accepted_refs(work, key))
    if decision["verdict"] == "accepted" and not info["accepted_refs"] and not accepted_receipt(work, key):
        return "stale" if "provenance" in work.uses else "unverified"
    return decision["verdict"]


def assignment_progress(work, keys):
    """Collect work awaiting a decision without equating publication with adoption."""
    progress = {key: {"reply_ids": [], "published_refs": []} for key in keys}
    for key, reply in work.ext("delegation")["replies"].items():
        if reply["assignment_id"] in progress:
            item = progress[reply["assignment_id"]]
            group = "late_reply_ids" if reply["late"] else "reply_ids"
            item.setdefault(group, []).append(key)
    for ref, artifact in work.artifacts.items.items():
        if artifact["actor"] in progress:
            progress[artifact["actor"]]["published_refs"].append(ref)
    for key, info in progress.items():
        assignment = work.ext("delegation")["assignments"][key]
        state = assignment["status"]
        if state == "prepared" and "launch" in assignment:
            launch = assignment["launch"]
            if not launch.get("session_id"):
                state = "awaiting-creation-receipt"
            else:
                state = "created" if launch.get("thread_id") else "awaiting-thread"
        if state == "bound":
            state = bound_progress(work, assignment, info)
        elif state == "returned":
            state = returned_progress(work, key, assignment["reply"], info)
        if assignment.get("host_cleanup") == "pending":
            state = "pending-cleanup"
        info["progress"] = state
    return progress


def diagnostics(work):
    assignments = work.ext("delegation")["assignments"]
    issues = {}
    if "provenance" in work.uses:
        for ref in work.artifacts.latest.values():
            if issue := work.artifacts.issue([ref]):
                issues[ref] = issue
    return {
        "assignment_progress": assignment_progress(work, assignments),
        "pending_assignments": {
            key: item.get("session_id") for key, item in assignments.items()
            if item["status"] in ("prepared", "bound")
        },
        "pending_host_cleanup": {
            key: item.get("session_id") for key, item in assignments.items()
            if item.get("host_cleanup") == "pending"
        },
        "pending_deliveries": [
            key for key, item in work.ext("delivery")["deliveries"].items() if item["status"] == "pending"
        ],
        "stale": list(issues),
        "version_issues": issues,
    }
