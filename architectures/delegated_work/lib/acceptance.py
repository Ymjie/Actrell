"""Resolve a concrete selection and verify its dependencies and obligations."""

from ....kernel.values import distinct
from . import facts, files
from .selection import Selection


def final_selection(work, versions, delivery_ids):
    refs, selected = list(versions), list(delivery_ids)
    recorded = work.state["deliveries"]
    if selected:
        if len(selected) != len(set(selected)) or len(refs) != len(set(refs)):
            raise ValueError("duplicate delivery receipt or version")
        if set(selected) - recorded.keys():
            raise ValueError("unknown delivery request")
        entries = [ref for key in selected for ref in recorded[key]["files"]]
        if len(set(entries)) != len(entries):
            raise ValueError("duplicate version across delivery receipts")
        if refs and set(refs) != set(entries):
            raise ValueError("delivery versions disagree with receipt")
        refs = entries
    elif work.state["delivery_dir"] and refs:
        signed = (key for key, item in reversed(recorded.items())
                  if item["status"] == "signed" and set(item["files"]) == set(refs))
        match = next(signed, None)
        if match is not None:
            selected.append(match)
    return Selection("finish", tuple(refs), tuple(selected))


def select_evidence(work, evidence, gaps):
    records = {item["evidence_id"]: item for item in work.state["evidence"]}
    explicit = evidence is not None
    ids = distinct(evidence) if explicit else records
    used = []
    for key in ids:
        item = records.get(key)
        issue = facts.evidence_issue(work, item)
        if issue:
            if explicit:
                gaps.append(f"{key}: {issue}")
        else:
            used.append(item)
    return used


def check_pending(work, phase, gaps):
    data = work.data
    if data["status"] != "active":
        gaps.append(f"work item is {data['status']}")
    if phase != "delivery":
        pending = [key for key, item in work.state["assignments"].items() if item["status"] in ("prepared", "bound")]
        if pending:
            gaps.append(f"close pending assignments: {pending}")
        if any(item["status"] == "pending" for item in work.state["deliveries"].values()):
            gaps.append("resume the pending delivery")


def check_selection(work, refs, receipts, gaps):
    if len(refs) != len(set(refs)):
        gaps.append("duplicate selected version")
    for ref in distinct(refs):
        try:
            work.artifacts.require(ref)
        except ValueError as error:
            gaps.append(str(error))
    for key in receipts:
        if not facts.accepted_receipt(work, key):
            gaps.append(f"require current accepted receipt: {key}")


def check_completion(work, refs, used, gaps):
    missing = set(work.state["expected"]) - {ref.partition("@")[0] for ref in refs}
    if missing:
        gaps.append(f"select expected deliverables: {sorted(missing)}")
    if work.state["delivery_dir"] and not refs:
        gaps.append("select file versions for delivery")
    supported = {item["criterion"] for item in used}
    for criterion in work.criteria:
        if criterion not in supported:
            gaps.append(f"add current evidence for: {criterion}")


def check_signatures(work, selected, gaps):
    if not selected:
        gaps.append("obtain a signed delivery receipt")
    for key in selected:
        receipt = work.state["deliveries"][key]
        if receipt["status"] != "signed":
            gaps.append(f"unsigned delivery: {key}")
        else:
            gaps.extend(files.verify(work, receipt))


def evaluate(work, selection, *, gaps=(), receipts=(), evidence=None):
    phase = selection.phase
    refs, selected = list(selection.deliver), list(selection.delivery_ids)
    gaps = list(gaps)
    check_pending(work, phase, gaps)
    check_selection(work, refs, receipts, gaps)
    used = select_evidence(work, evidence, gaps)
    if phase == "finish":
        check_completion(work, refs, used, gaps)
    covered = {ref for item in used for ref in facts.evidence_refs(work, item)}
    if uncovered := set(refs) - covered:
        gaps.append(f"add evidence for versions: {sorted(uncovered)}")
    content_ready = not gaps
    if phase == "finish" and (work.state["delivery_dir"] or selected):
        check_signatures(work, selected, gaps)
    return {
        "ready": not gaps, "content_ready": content_ready, "gaps": distinct(gaps), "deliver": refs,
        "delivery": selected[0] if len(selected) == 1 else None, "delivery_ids": selected,
        "acceptance_receipts": list(receipts),
        "acceptance_evidence": [item["evidence_id"] for item in used], "acceptance_versions": refs,
    }


def finish(work, selection):
    check = work.model.assess(work, selection)
    if check["ready"]:
        work.data["status"] = "complete"
        work.state.update(completion=check.copy(), deliver=check["deliver"],
                          delivery=check["delivery"], delivery_ids=check["delivery_ids"])
        work.changed("completed", selection=check)
    else:
        work.discard()
    return work.response(**check)
