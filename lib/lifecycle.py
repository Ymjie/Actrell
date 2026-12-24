"""Stage transitions, progress and host reconciliation."""

from ..kernel.values import distinct, nonempty
from . import facts
from .selection import Selection


def transition(work_item, call):
    args = call.params
    if work_item.assignment:
        raise ValueError("transition requires the main session")
    name = nonempty(args["name"])
    reason = nonempty(args["reason"])
    data, origin = work_item.data, work_item.stage
    result = work_item.model.assess(work_item, Selection("exit", tuple(args["carry"])))
    gaps = result["gaps"]
    requirements = distinct([*origin["work_requirements"], *args["require"]])
    if any(stage["name"] == name for stage in data["stages"].values()):
        gaps.append("choose a new stage name")
    try:
        stage = work_item.store.new_stage(args["architecture"], args["by"] or "model", name, reason,
                                          len(data["stages"]) + 1, requirements, args["stage_require"],
                                          distinct(args["carry"]))
    except (OSError, ValueError) as error:
        gaps.append(str(error))
    result.update(ready=not gaps, from_stage=origin["id"], architecture=args["architecture"], carry=args["carry"])
    if gaps:
        return work_item.response(**result)
    origin.update(carry=distinct(args["carry"]), acceptance=result.copy())
    origin.update(status="sealed", sealed_revision=work_item.base_revision + 1)
    work_item.changed("sealed", next_stage=stage["id"], carry=args["carry"])
    data.update(host_features=sorted(work_item.host.supported), recovery_actions=list(work_item.host.recovery_actions))
    data["stages"][stage["id"]] = stage
    data["current_stage"] = stage["id"]
    work_item.attach(stage)
    work_item.start_stage()
    result.update(to_stage=stage["id"], required_features=stage["features"])
    return work_item.response(**result, reused=False)


def resume(work, args):
    if work.data["status"] not in ("complete", "cancelled"):
        reconcile(work, args)
    pending = [key for key, item in work.data["deliveries"].items() if item["status"] == "pending"]
    return work.response(pending=pending)


def reconcile(work_item, call):
    args = call.params
    data = work_item.data
    if data["status"] == "blocked":
        data["status"] = "active"
        work_item.changed("resumed")
    if work_item.observation != work_item.data["main_history"][-1] and work_item.observation:
        work_item.data["main_history"].append(work_item.observation)
        work_item.changed("main-observed")
    if not args["live_session"] and not args["no_live_sessions"]:
        return
    live = set(args["live_session"])
    for key, item in work_item.data["assignments"].items():
        if item["status"] != "bound":
            continue
        verification = "reported-live" if item["session_id"] in live else "unconfirmed"
        if item.get("verification") != verification:
            item["verification"] = verification
            work_item.changed("session-observed", id=key, verification=verification)


def manage(work_item, call):
    args = call.params
    cmd, data = call.action, work_item.data
    work_item.data["decisions"].append(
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
