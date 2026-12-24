"""Resolve a concrete selection and verify its dependencies and obligations."""

from . import facts
from ..architectures import Selection
from ..manifest import require_capability
from ...kernel.declarations import names
from ...kernel.policy import invoke
from ...kernel.values import distinct


def final_selection(work, versions, delivery_ids):
    refs, selected = list(versions), list(delivery_ids)
    recorded = work.ext("delivery")["deliveries"]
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
    elif work.ext("delivery")["delivery_dir"] and refs:
        for key, item in reversed(recorded.items()):
            if item["status"] == "signed" and set(item["files"]) == set(refs):
                selected = [key]
                break
    return Selection("finish", tuple(refs), tuple(selected))


def select_evidence(work, decision, gaps):
    if "evidence" not in work.uses:
        if decision.get("evidence"):
            require_capability(work, "acceptance", "evidence")
        return []
    data = work.data
    records = {item["evidence_id"]: item for item in data["extensions"]["evidence"]["evidence"]}
    explicit = "evidence" in decision
    ids = distinct(names(decision["evidence"], "acceptance evidence")) if explicit else records
    used = []
    for key in ids:
        item = records.get(key)
        issue = facts.evidence_issue(work, item)
        if issue:
            if explicit:
                gaps.append(f"{key}: {issue}")
        elif explicit or item["stage"] == work.stage["id"] or item["criterion"] in data["extensions"]["evidence"]["criteria"]:
            used.append(item)
    return used


def evaluate(work, selection):
    phase = selection.phase
    refs, selected = list(selection.deliver), list(selection.delivery_ids)
    data = work.data
    decision = invoke(work, "acceptance", selection) or {}
    if decision.keys() - {"gaps", "receipts", "versions", "evidence"}:
        raise ValueError("invalid architecture acceptance decision")
    gaps = names(decision.get("gaps", []), "acceptance gaps")
    if data["status"] != "active":
        gaps.append(f"work item is {data['status']}")
    if phase != "delivery":
        pending = [key for key, item in data["extensions"]["delegation"]["assignments"].items() if item["status"] in ("prepared", "bound")]
        if pending:
            gaps.append(f"close pending assignments: {pending}")
        if any(item["status"] == "pending" for item in data["extensions"]["delivery"]["deliveries"].values()):
            gaps.append("resume the pending delivery")
    if len(refs) != len(set(refs)):
        gaps.append("duplicate selected version")
    versions = distinct([*refs, *names(decision.get("versions", []), "acceptance versions")])
    if versions:
        require_capability(work, "acceptance", "provenance")
    for ref in versions:
        try:
            work.artifacts.require(ref)
        except ValueError as error:
            gaps.append(str(error))
    receipts = distinct(names(decision.get("receipts", []), "acceptance receipts"))
    for key in receipts:
        if not facts.accepted_receipt(work, key):
            gaps.append(f"require current accepted receipt: {key}")

    used = select_evidence(work, decision, gaps)
    if phase == "finish":
        missing = set(data["extensions"]["provenance"]["expected"]) - {ref.partition("@")[0] for ref in refs}
        if missing:
            gaps.append(f"select expected deliverables: {sorted(missing)}")
        if data["extensions"]["delivery"]["delivery_dir"] and not refs:
            gaps.append("select file versions for delivery")
        supported = {item["criterion"] for item in used
                     if data["extensions"]["evidence"]["criteria"] or item["stage"] == work.stage["id"]}
        for criterion in work.criteria:
            if criterion not in supported:
                gaps.append(f"add current evidence for: {criterion}")
    if phase != "exit" and "evidence" in work.uses:
        covered = {ref for item in used for ref in facts.evidence_refs(work, item)}
        if uncovered := set(refs) - covered:
            gaps.append(f"add evidence for versions: {sorted(uncovered)}")
    content_ready = not gaps
    if phase == "finish" and (data["extensions"]["delivery"]["delivery_dir"] or selected):
        from ..delivery.transactions import verify

        require_capability(work, "acceptance", "delivery")
        if not selected:
            gaps.append("obtain a signed delivery receipt")
        for key in selected:
            receipt = data["extensions"]["delivery"]["deliveries"][key]
            if receipt["status"] != "signed":
                gaps.append(f"unsigned delivery: {key}")
            else:
                gaps.extend(verify(work, receipt))
    return {
        "ready": not gaps, "content_ready": content_ready, "gaps": distinct(gaps), "deliver": refs,
        "delivery": selected[0] if len(selected) == 1 else None, "delivery_ids": selected,
        "close_assignments": dict(work.closed), "acceptance_receipts": receipts,
        "acceptance_evidence": [item["evidence_id"] for item in used], "acceptance_versions": versions,
    }
