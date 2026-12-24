"""Stage boundaries, preflight, progress and reconciliation."""

from copy import deepcopy

from ..kernel.runtime import evaluate
from ..kernel.errors import InvalidState, PermissionDenied
from ..kernel.declarations import names
from ..kernel.values import distinct, nonempty
from .evidence import acceptance, facts
from ..kernel.stages import new_stage as stage_record, switch
from .delivery import signed_status
from .delegation.context import context
from .evidence.selection import Selection
from ..kernel.contracts import Request
from .manifest import required_uses


def new_stage(model, chosen_by, name, reason, number, requirements, inherited, local, required_uses):
    local = distinct(names(local, "stage requirements"))
    if missing := required_uses.difference(model.uses):
        raise InvalidState(f"{model.name} lacks required capabilities in uses: {sorted(missing)}")
    return {
        **stage_record(model, number),
        "name": nonempty(name), "chosen_by": chosen_by, "reason": nonempty(reason),
        "default_criterion": model.default_criterion, "inherited": inherited,
        "required_uses": sorted(required_uses), "stage_requirements": local, "work_requirements": list(requirements),
        "features": distinct([*model.required_features, *requirements, *local]),
    }


def transition(work_item, call):
    args = call.params
    if work_item.assignment:
        raise ValueError("transition requires the main session")
    name = nonempty(args["name"])
    reason = nonempty(args["reason"])
    data, origin = work_item.data, work_item.stage
    result = acceptance.evaluate(work_item, Selection("exit", tuple(args["carry"])))
    gaps = result["gaps"]
    requirements = distinct([*origin["work_requirements"], *args["require"]])
    if any(stage["name"] == name for stage in data["stages"].values()):
        gaps.append("choose a new stage name")
    try:
        target = work_item.store.load_model(args["architecture"])
        stage = new_stage(
            target,
            args["by"] or "model",
            name,
            reason,
            len(data["stages"]) + 1,
            requirements,
            distinct(args["carry"]),
            args["stage_require"],
            required_uses(data["extensions"]["evidence"]["criteria"], data["extensions"]["provenance"]["expected"], data["extensions"]["delivery"]["delivery_dir"], args["carry"]),
        )
        target.require(work_item.host, stage["features"])
    except (OSError, ValueError) as error:
        gaps.append(str(error))
    result.update(ready=not gaps, from_stage=origin["id"], architecture=args["architecture"], carry=args["carry"])
    if gaps:
        return work_item.response(**result)
    origin.update(carry=distinct(args["carry"]), acceptance=result.copy())
    delegation = work_item.ext("delegation")
    delegation.update(host_features=sorted(work_item.host.supported), recovery_actions=list(work_item.host.recovery_actions))
    switch(work_item, target, stage, params={"outcome": delegation["outcome"], "inherited": stage["inherited"]},
           details={"carry": args["carry"]})
    result.update(to_stage=stage["id"], required_features=stage["features"])
    return work_item.response(**result, reused=False)


def resume(work, args):
    if work.data["status"] not in ("complete", "cancelled"):
        reconcile(work, args)
    pending = [key for key, item in work.ext("delivery")["deliveries"].items() if item["status"] == "pending"]
    return work.response(pending=pending)


def reconcile(work_item, call):
    args = call.params
    data = work_item.data
    if data["status"] == "blocked":
        data["status"] = "active"
        work_item.changed("resumed")
    if work_item.observation != data["extensions"]["delegation"]["main_history"][-1] and work_item.observation:
        data["extensions"]["delegation"]["main_history"].append(work_item.observation)
        work_item.changed("main-observed")
    if args["live_session"] or args["no_live_sessions"]:
        live = set(args["live_session"] or [])
        for key, item in data["extensions"]["delegation"]["assignments"].items():
            if item["status"] == "bound":
                verification = "reported-live" if item["session_id"] in live else "unconfirmed"
                if item.get("verification") != verification:
                    item["verification"] = verification
                    work_item.changed("session-observed", id=key, verification=verification)


def preflight(work, call):
    args = call.params
    stage = call.stage
    check = None
    if not stage and not work.assignment and work.data["status"] == "active":
        if args["deliver"] or args["delivery"] or (args["brief"] and "finish" in work.permissions):
            # Status describes committed facts even if preflight would close assignments.
            data = deepcopy(work.data)
            draft = work.store.from_snapshot(data, work.model)
            draft.artifacts.files = work.artifacts.files
            finish = Request("finish", {"deliver": args["deliver"], "delivery": args["delivery"]})
            try:
                check = evaluate(draft, finish, None, True, None)
            except ValueError as exc:
                if args["deliver"] or args["delivery"]:
                    raise
                check = {"gaps": [str(exc)]}
            for key in work.response():
                check.pop(key, None)
    return check


def resumed(work, args, result):
    for key in result["pending"]:
        from .delivery.transactions import recover

        recover(work.store, key)
    return status(work.store.load(), args)


def status(work_item, call):
    args = call.params
    check = preflight(work_item, call) if call.action == "status" else None
    if work_item.assignment:
        if call.action == "status" and args["brief"] and not args["delivery"] and not args["deliver"]:
            return work_item.response(**context(work_item, brief=True))
        raise PermissionDenied("only brief status is available for this assignment")
    data = work_item.data
    resume = call.action == "resume"
    if not resume and call.stage:
        if args["delivery"] or args["deliver"]:
            raise ValueError("delivery preflight uses the current stage")
        stage = data["stages"][call.stage]
        details = (
            {}
            if args["brief"]
            else {k: [item for item in records if item["stage"] == call.stage] for k, records in (("evidence", data["extensions"]["evidence"]["evidence"]), ("decisions", data["extensions"]["delegation"]["decisions"]))}
        )
        if not args["brief"]:
            details["replies"] = {key: item for key, item in data["extensions"]["delegation"]["replies"].items() if item["stage"] == call.stage}
        return work_item.response(stage=stage, **details)
    report = facts.diagnostics(work_item)
    accepted = [key for key, item in report["assignment_progress"].items() if item["progress"] == "accepted"]
    if not resume and args["brief"]:
        info = {
            "architecture": work_item.stage["model"],
            "accepted_count": len(accepted),
            "ready": None,
            "gaps": check["gaps"] if check else [],
        }
    else:
        info = {
            "native": data["extensions"]["native_sync"]["native"], "decisions": data["extensions"]["delegation"]["decisions"], "evidence": data["extensions"]["evidence"]["evidence"],
            "assignments": data["extensions"]["delegation"]["assignments"], "stages": data["stages"], "deliveries": data["extensions"]["delivery"]["deliveries"],
            "main_history": data["extensions"]["delegation"]["main_history"],
        }
        info.update(
            **context(work_item), replies=data["extensions"]["delegation"]["replies"], accepted=sorted(accepted),
            completion=data["extensions"]["evidence"].get("completion"),
            deliver=data["extensions"]["delivery"].get("deliver", []), delivery=data["extensions"]["delivery"].get("delivery"),
        )
        bound = {s for s in report["pending_assignments"].values() if s}
        if resume and (args["live_session"] or args["no_live_sessions"]):
            live = set(args["live_session"] or [])
            info.update(live_sessions=sorted(bound & live), unconfirmed_sessions=sorted(bound - live))
        elif bound:
            info["verify_sessions"] = sorted(bound)
    if check and (args["deliver"] or args["delivery"]):
        info.update(check)
    signed_status(work_item, call, info, resume)
    return work_item.response(**report, **info)


def manage(work_item, call):
    args = call.params
    cmd, data = call.action, work_item.data
    data["extensions"]["delegation"]["decisions"].append(
        {
            "action": cmd,
            "reason": nonempty(args["reason"]),
            "stage": work_item.stage["id"],
            "revision": work_item.base_revision + 1,
            "actor": work_item.actor.id,
        }
    )
    if cmd == "block":
        data["status"] = "blocked"
    elif cmd == "cancel":
        report = facts.diagnostics(work_item)
        pending = report["pending_assignments"] or report["pending_deliveries"]
        data["status"] = "cancelling" if pending else "cancelled"
    work_item.changed(data["status"] if cmd != "decide" else "decision", reason=args["reason"])
    return work_item.response(**facts.diagnostics(work_item))
