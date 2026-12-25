"""Progress and host reconciliation."""

from ....kernel.values import nonempty
from . import facts


def resume(work, args):
    if work.data["status"] not in ("complete", "cancelled"):
        reconcile(work, args)
    pending = [key for key, item in work.state["deliveries"].items() if item["status"] == "pending"]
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
    for key, item in work_item.state["assignments"].items():
        if item["status"] != "bound":
            continue
        verification = "reported-live" if item["session_id"] in live else "unconfirmed"
        if item.get("verification") != verification:
            item["verification"] = verification
            work_item.changed("session-observed", id=key, verification=verification)


def manage(work_item, call):
    args = call.params
    cmd, data = call.action, work_item.data
    work_item.state["decisions"].append(
        {
            "action": cmd,
            "reason": nonempty(args["reason"]),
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
