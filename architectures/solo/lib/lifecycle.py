"""Progress and host reconciliation."""

from ....kernel.values import nonempty
from . import facts


def resume(work):
    if work.data["status"] not in ("complete", "cancelled"):
        reconcile(work)
    return work.response(pending=facts.pending_deliveries(work))


def reconcile(work_item):
    data = work_item.data
    if data["status"] == "blocked":
        data["status"] = "active"
        work_item.changed("resumed")
    if work_item.observation != work_item.data["main_history"][-1] and work_item.observation:
        work_item.data["main_history"].append(work_item.observation)
        work_item.changed("main-observed")


def record(work, action, reason):
    work.state["decisions"].append({
        "action": action, "reason": nonempty(reason),
        "revision": work.base_revision + 1, "actor": work.actor.id,
    })
    event = "decision" if action == "decide" else work.data["status"]
    work.changed(event, reason=reason)
    return work.response(**facts.diagnostics(work))
