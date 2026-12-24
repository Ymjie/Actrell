"""Independent review rules shared by the two team workflows."""

from ...kernel.errors import PermissionDenied
from ...lib import facts, team
from ...lib.commands import FLAG, REQUIRED, Command, Field

REVIEW = {"independent-review", "original-first"}
RECEIPT_FIELDS = {"assignment": Field(), "brief": FLAG}
GRANT_FIELDS = {"assignment": REQUIRED, "input": Field(required=True, repeat=True)}


def review_command(handler):
    return Command("write", handler, {
        "ref": Field(repeat=True, excludes=("criterion",), description="granted version to review"),
        "criterion": Field(requires=("evidence_id",), description="exact criterion for a text judgment"),
        "evidence_id": Field(requires=("criterion",), description="current evidence for the criterion"),
        "verdict": Field(required=True, choices=("pass", "fail", "uncertain")),
        "basis": REQUIRED,
    }, "record an independent review", require_any=("ref", "criterion"))


def check_reviewer(work, params):
    if params["output_dir"]:
        raise PermissionDenied("independent reviewer is read-only")
    if "original-first" in work.stage["features"]:
        inputs = params["input"]
        if not inputs or any(not work.artifacts.require(ref)["original"] for ref in inputs):
            raise PermissionDenied("original-first needs only original inputs before the baseline")


def check_handoff(work, key, verdict):
    if verdict != "accepted" or not REVIEW.intersection(work.stage["features"]):
        return
    if not any(work.state[field].get(key) for field in ("reviews", "criterion_reviews")):
        raise PermissionDenied("missing explicit conclusions via review")


def baseline(work, basis):
    if "original-first" not in work.stage["features"] or work.actor.id in work.state["baselines"]:
        raise PermissionDenied("baseline unavailable")
    return {"basis": basis, "refs": list(work.assignment["inputs"]), "revision": work.base_revision + 1}


def check_independence(work, assignment, request):
    prior = team.related_assignments(work, assignment["assignment_id"], request)
    if prior and "original-first" in work.stage["features"]:
        raise ValueError("original-first needs a fresh session")
    pending = set(assignment["inputs"])
    visited = set()
    while prior and pending:
        ref = pending.pop()
        visited.add(ref)
        artifact = work.artifacts.items[ref]
        if artifact["actor"] in prior:
            raise ValueError(f"use an independent session to review {ref}")
        pending.update(set(artifact["sources"]) - visited)


def granted_refs(work):
    return {ref for grant in work.state.get("grants", ()) if grant["id"] == work.actor.id for ref in grant["refs"]}


def can_grant(work, key):
    item = work.data["assignments"].get(key)
    baseline = work.state["baselines"].get(key)
    return (
        "original-first" in work.stage["features"] and item is not None and item["identity"] == "reviewer"
        and item["status"] == "bound" and item["parent"] == work.actor.id and item["stage"] == work.stage["id"]
        and baseline is not None and not work.artifacts.stale(baseline["refs"])
    )


def grant(work, params):
    key = params["assignment"]
    if not can_grant(work, key):
        raise ValueError("grant needs your bound original-first reviewer with a current baseline")
    item = work.data["assignments"][key]
    refs = [ref for ref in dict.fromkeys(params["input"]) if ref not in item["inputs"]]
    if any(work.artifacts.items[ref]["original"] for ref in refs if ref in work.artifacts.items):
        raise ValueError("baseline originals are fixed, use a fresh reviewer for other originals")
    return refs


def valid_evidence(work, key):
    item = next((item for item in work.data["evidence"] if item["evidence_id"] == key), None)
    return facts.evidence_issue(work, item) is None


def latest_evidence(work):
    return {item["criterion"]: item["evidence_id"] for item in work.data["evidence"]
            if item["criterion"] in work.criteria and (item["stage"] == work.stage["id"] or item["criterion"] in work.data["criteria"])}


def review(work, params):
    actor = work.data["assignments"][work.actor.id]
    refs, criterion = params["ref"], params["criterion"]
    result = {"verdict": params["verdict"], "basis": params["basis"], "revision": work.base_revision + 1}
    if criterion:
        if "original-first" in work.stage["features"]:
            raise ValueError("original-first reviews a final version granted after the baseline")
        if team.related_assignments(work, actor["assignment_id"]):
            raise ValueError("a judgment review needs a fresh session")
        key = params["evidence_id"]
        if latest_evidence(work).get(criterion) != key or not valid_evidence(work, key):
            raise ValueError("use the current evidence ID for this acceptance criterion")
        return {**result, "criterion": criterion, "evidence_id": key, "dependencies": list(actor["inputs"])}
    if not set(refs).issubset(actor["inputs"]):
        raise ValueError("supply only explicitly granted versions for a file review")
    if "original-first" in work.stage["features"] and not set(refs) <= granted_refs(work):
        raise ValueError("review only final references granted after the baseline")
    return {**result, "checked": refs}


def file_reviews(work, result):
    originals = [ref for ref in work.assignment["inputs"] if work.artifacts.items[ref]["original"]]
    details = {key: result[key] for key in ("verdict", "basis", "revision")}
    return {
        ref: {**details, "dependencies": [*originals, ref], "digest": work.artifacts.items[ref]["digest"]}
        for ref in result["checked"]
    }


def current_review(work, target, review, latest):
    if work.artifacts.stale(review["dependencies"]):
        return False
    if "evidence_id" in review:
        key = review["evidence_id"]
        return latest.get(target) == key and valid_evidence(work, key)
    return work.artifacts.items[target]["digest"] == review["digest"]


def receipts(work, call):
    params = call.params
    result = {}
    latest = latest_evidence(work)
    selected = params["assignment"]
    for key, item in work.data["assignments"].items():
        if item["stage"] != work.stage["id"] or item["identity"] != "reviewer" or selected and key != selected:
            continue
        baseline = work.state.get("baselines", {}).get(key)
        if baseline and params["brief"]:
            baseline = {name: baseline[name] for name in ("refs", "revision")}
        entry = {
            "verdict": item.get("reply", {}).get("verdict"),
            "baseline": baseline, "grants": [g for g in work.state.get("grants", ()) if g["id"] == key],
        }
        for field, label in (("reviews", "reviews"), ("criterion_reviews", "criteria")):
            entry[label] = {}
            for target, record in work.state.get(field, {}).get(key, {}).items():
                current = current_review(work, target, record, latest)
                if params["brief"]:
                    record = {k: record[k] for k in ("verdict", "revision", "evidence_id") if k in record}
                entry[label][target] = {**record, "current": current}
        result[key] = entry
    if selected and not result:
        raise ValueError("unknown review assignment in this stage")
    return work.response(stage=work.stage["id"], result=result)


def require_reviews(work, selection, result):
    files = bool(selection.deliver) or "original-first" in work.stage["features"]
    field = "reviews" if files else "criterion_reviews"
    targets = set(selection.deliver if files else work.criteria)
    latest = {} if files else latest_evidence(work)
    passed, failed = set(), set()
    for key, records in work.state.get(field, {}).items():
        item = work.data["assignments"][key]
        if item.get("reply", {}).get("verdict") != "accepted":
            continue
        for target, record in records.items():
            if targets and target not in targets or not current_review(work, target, record, latest):
                continue
            if record["verdict"] == "pass":
                passed.add(target)
                if key not in result["receipts"] and facts.accepted_receipt(work, key):
                    result["receipts"].append(key)
            else:
                failed.add(target)
    missing = targets - (passed - failed)
    if missing or not passed - failed:
        label = "" if files else "criteria "
        result["gaps"].append(f"independent-review needs current passing conclusions for {label}{sorted(missing)}")
    if not files:
        result["evidence"] = list(latest.values())


def review_steps(staged):
    steps = ["选择未参与编制及上游工作的只读复核者，明确判定口径、阈值、单位和样本范围。"]
    if staged:
        steps.append("先只授权固定原件。核对初判后再授权冻结的成品。原件变化时重新委派初判。")
    else:
        steps.append("文件按版本复核。纯判断先登记依据，将条件、依据和最新证据 ID 交给新的复核者。")
    steps.append("核对逐项结论和依据，再决定是否采纳。否定结论仍阻止通过，改版后重核受影响项。")
    return steps


def instructions(work):
    staged = "original-first" in work.stage["features"]
    if work.actor.identity == "reviewer":
        if staged and work.actor.id not in work.state.get("baselines", {}):
            return {"actions": ["baseline"], "steps": ["只读原件，独立核算并登记方法和初判，报告上级。"]}
        if staged and not granted_refs(work):
            return {"actions": [], "wait": "已提交初判，等待上级授权成品。"}
        steps = ["逐项登记判断和具体依据。结论和依据相同的授权版本可合并核验。"]
        if not staged:
            steps.append("纯判断按验收条件和最新证据 ID 核对。依据更新后重新复核。")
        return {"actions": ["review"], "steps": steps, "reply": "报告判断、版本或证据 ID 和核对依据。"}
    if work.actor.identity == "member":
        return {"reply": "报告核对结果和依据。已发布文件时附上实际版本。"}
    actions = set(work.permissions)
    if not any(can_grant(work, key) for key in work.state["baselines"]):
        actions.discard("grant-input")
    guide = {"actions": sorted(actions), "role_constraints": {"reviewer": {
        "read_only": True, "initial_inputs": "originals" if staged else "granted",
    }}}
    if REVIEW.intersection(work.stage["features"]):
        guide["steps"] = review_steps(staged)
    return guide
