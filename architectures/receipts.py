"""Team policy shared by the implementation and shared-work architectures."""

from trellis.core.architectures import Decision, Driver, GrantInputs

REVIEW = {"independent-review", "original-first"}


def prior_assignments(view, assignment, session, thread):
    return {
        key for key, item in view.assignments.items()
        if key != assignment.id and (item.session_id == session or thread and item.thread_id == thread)
    }


def check_independence(view, assignment, params):
    prior = prior_assignments(view, assignment, params["session_id"], params["thread_id"])
    if prior and "original-first" in view.features:
        raise ValueError("original-first needs a fresh session")
    pending = set(assignment.inputs)
    visited = set()
    while prior and pending:
        ref = pending.pop()
        visited.add(ref)
        artifact = view.artifacts[ref]
        if artifact.actor in prior:
            raise ValueError(f"use an independent session to review {ref}")
        pending.update(set(artifact.sources) - visited)


def granted_refs(view):
    return {ref for grant in view.state.get("grants", ()) if grant["id"] == view.actor_id for ref in grant["refs"]}


def grant(view, params):
    key = params["assignment"]
    item = view.assignments.get(key)
    if (not item or item.status != "bound" or item.parent != view.actor_id or item.stage_id != view.stage_id
            or item.identity != "reviewer" or "original-first" not in view.features):
        raise ValueError("grant needs your bound original-first reviewer")
    baseline = view.state.get("baselines", {}).get(key)
    if not baseline or not view.current(baseline["refs"]):
        raise ValueError("record a current baseline before granting files")
    refs = tuple(ref for ref in dict.fromkeys(params["input"]) if ref not in item.inputs)
    if any(view.artifacts[ref].original for ref in refs if ref in view.artifacts):
        raise ValueError("baseline originals are fixed, use a fresh reviewer for other originals")
    operations = (GrantInputs(key, refs),) if refs else ()
    return Decision({"assignment": key, "granted": refs}, operations)


def latest_evidence(view):
    return {item.criterion: item.evidence_id for item in view.evidence
            if item.criterion in view.criteria and (item.stage_id == view.stage_id or item.criterion in view.user_criteria)}


def review(view, params):
    actor = view.assignments[view.actor_id]
    refs, criterion = params["ref"], params["criterion"]
    if bool(refs) == bool(criterion) or params["verdict"] not in ("pass", "fail", "uncertain"):
        raise ValueError("review one criterion or granted files with pass, fail or uncertain")
    result = {"verdict": params["verdict"], "basis": params["basis"], "revision": view.next_revision}
    if criterion:
        if "original-first" in view.features:
            raise ValueError("original-first reviews a final version granted after the baseline")
        if prior_assignments(view, actor, actor.session_id, actor.thread_id):
            raise ValueError("a judgment review needs a fresh session")
        key = params["evidence-id"]
        if not key or latest_evidence(view).get(criterion) != key or not view.valid_evidence(key):
            raise ValueError("use the current --evidence-id for this acceptance criterion")
        return Decision({**result, "criterion": criterion, "evidence_id": key, "dependencies": actor.inputs})
    if params["evidence-id"] or not set(refs).issubset(actor.inputs):
        raise ValueError("supply only explicitly granted versions for a file review")
    if "original-first" in view.features and not set(refs) <= granted_refs(view):
        raise ValueError("review only final references granted after the baseline")
    return Decision({**result, "checked": refs})


def record_review(view, state, result):
    actor = view.actor_id
    if "criterion" in result:
        current = dict(state.get("criterion_reviews", {}))
        current[actor] = {**current.get(actor, {}), result["criterion"]: result}
        state["criterion_reviews"] = current
        return
    reviews = dict(state.get("reviews", {}))
    records = dict(reviews.get(actor, {}))
    originals = [ref for ref in view.assignments[actor].inputs if view.artifacts[ref].original]
    details = {k: result[k] for k in ("verdict", "basis", "revision")}
    for ref in result["checked"]:
        records[ref] = {**details, "dependencies": [*originals, ref], "digest": view.artifacts[ref].digest}
    reviews[actor] = records
    state["reviews"] = reviews


def current_review(view, target, review, latest):
    if not view.current(review["dependencies"]):
        return False
    if "evidence_id" in review:
        key = review["evidence_id"]
        return latest.get(target) == key and view.valid_evidence(key)
    return view.artifacts[target].digest == review["digest"]


def receipts(view, params):
    result = {}
    latest = latest_evidence(view)
    selected = params["assignment"]
    for key, item in view.assignments.items():
        if item.stage_id != view.stage_id or item.identity != "reviewer" or selected and key != selected:
            continue
        baseline = view.state.get("baselines", {}).get(key)
        if baseline and params["brief"]:
            baseline = {name: baseline[name] for name in ("refs", "revision")}
        entry = {
            "session_id": item.session_id, "verdict": item.reply.verdict if item.reply else None,
            "baseline": baseline, "grants": [g for g in view.state.get("grants", ()) if g["id"] == key],
        }
        for field, label in (("reviews", "reviews"), ("criterion_reviews", "criteria")):
            entry[label] = {}
            for target, record in view.state.get(field, {}).get(key, {}).items():
                current = current_review(view, target, record, latest)
                if params["brief"]:
                    record = {k: record[k] for k in ("verdict", "revision", "evidence_id") if k in record}
                entry[label][target] = {**record, "current": current}
        result[key] = entry
    if selected and not result:
        raise ValueError("unknown review assignment in this stage")
    return Decision(result)


def require_reviews(view, selection, result):
    files = bool(selection.deliver) or "original-first" in view.features
    field = "reviews" if files else "criterion_reviews"
    targets = set(selection.deliver if files else view.criteria)
    latest = {} if files else latest_evidence(view)
    passed, failed = set(), set()
    for key, records in view.state.get(field, {}).items():
        item = view.assignments[key]
        if not item.reply or item.reply.verdict != "accepted":
            continue
        for target, record in records.items():
            if targets and target not in targets or not current_review(view, target, record, latest):
                continue
            if record["verdict"] == "pass":
                passed.add(target)
                if key not in result["receipts"] and view.accepted_receipt(key):
                    result["receipts"].append(key)
            else:
                failed.add(target)
    missing = targets - (passed - failed)
    if missing or not passed - failed:
        label = "" if files else "criteria "
        result["gaps"].append(f"independent-review needs current passing conclusions for {label}{sorted(missing)}")
    if not files:
        result["evidence"] = list(latest.values())


class TeamDriver(Driver):
    def guidance(self, view):
        staged = "original-first" in view.features
        if view.identity == "reviewer":
            if staged and view.actor_id not in view.state.get("baselines", {}):
                return {"actions": ["coord:baseline"], "steps": ["只读原件，独立核算并登记初判。"]}
            if staged and not granted_refs(view):
                return {"actions": [], "wait": "已提交初判，等待上级授权成品。"}
            return {"actions": ["coord:review"], "reply": "报告判断、版本或证据 ID 和核对依据。"}
        if view.identity == "member":
            return {"reply": "报告核对结果和依据。已发布文件时附上实际版本。"}
        actions = set(view.permissions)
        if not staged:
            actions.discard("coord:grant-input")
        return {"actions": sorted(actions), "role_constraints": {"reviewer": {
            "read_only": True, "initial_inputs": "originals" if staged else "granted",
        }}}

    def decide(self, view, request):
        action, params = request.action, request.params
        if action == "delegate" and params["identity"] == "reviewer":
            if params["output_dir"]:
                return Decision(denial="independent reviewer is read-only")
            if "original-first" in view.features:
                if not params["input"] or any(not view.artifacts[ref].original for ref in params["input"]):
                    return Decision(denial="original-first needs only original inputs before the baseline")
        if action in ("bind", "handoff"):
            item = view.assignments.get(params["assignment"])
            if item and item.identity == "reviewer":
                if action == "bind":
                    check_independence(view, item, params)
                elif params["verdict"] == "accepted" and REVIEW & view.features:
                    if not any(view.state.get(field, {}).get(item.id) for field in ("reviews", "criterion_reviews")):
                        return Decision(denial="missing explicit conclusions via coord review")
        if action == "coord:baseline":
            if "original-first" not in view.features or view.actor_id in view.state.get("baselines", {}):
                return Decision(denial="baseline unavailable")
            return Decision({"basis": params["basis"], "refs": view.assignments[view.actor_id].inputs,
                             "revision": view.next_revision})
        if action == "coord:grant-input":
            return grant(view, params)
        if action == "coord:review":
            return review(view, params)
        if action == "coord:receipts":
            return receipts(view, params)
        return Decision()

    def observe(self, view, changes):
        state = dict(view.state)
        for change in changes:
            if change.event == "inputs-granted":
                grant_item = {**change.details, "revision": view.next_revision}
                state["grants"] = [*state.get("grants", ()), grant_item]
            elif change.event == "coord":
                action, result = change.details["action"], change.details["result"]
                if action == "coord:baseline":
                    state["baselines"] = {**state.get("baselines", {}), view.actor_id: result}
                elif action == "coord:review":
                    record_review(view, state, result)
        return state

    def acceptance(self, view, selection):
        result = {"gaps": [], "receipts": []}
        if "delegation" in view.features:
            members = [a.id for a in view.assignments.values() if a.stage_id == view.stage_id
                       and a.identity == "member" and view.accepted_receipt(a.id)]
            if not members:
                result["gaps"].append("delegation needs a current accepted implementation receipt")
            result["receipts"].extend(members)
        required = view.stage_requirements if selection.phase == "exit" else view.features
        if REVIEW & required:
            require_reviews(view, selection, result)
        return result
