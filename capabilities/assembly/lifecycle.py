"""Stage boundaries, preflight, progress and reconciliation."""

from ...kernel.declarations import names
from ...kernel.errors import InvalidState, PermissionDenied
from ...kernel.stages import new_stage as stage_record, switch
from ...kernel.values import distinct, nonempty
from ..evidence import acceptance, facts
from ..evidence.selection import Selection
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
            required_uses(work_item.ext("evidence")["criteria"], work_item.ext("provenance")["expected"],
                          work_item.ext("delivery")["delivery_dir"], args["carry"]),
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
    if work_item.observation != work_item.ext("delegation")["main_history"][-1] and work_item.observation:
        work_item.ext("delegation")["main_history"].append(work_item.observation)
        work_item.changed("main-observed")
    if not args["live_session"] and not args["no_live_sessions"]:
        return
    live = set(args["live_session"])
    for key, item in work_item.ext("delegation")["assignments"].items():
        if item["status"] != "bound":
            continue
        verification = "reported-live" if item["session_id"] in live else "unconfirmed"
        if item.get("verification") != verification:
            item["verification"] = verification
            work_item.changed("session-observed", id=key, verification=verification)


def manage(work_item, call):
    args = call.params
    cmd, data = call.action, work_item.data
    work_item.ext("delegation")["decisions"].append(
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
