"""Read-only status, historical projections and finish preflight."""

from ....kernel.errors import PermissionDenied
from ....kernel.interfaces import overview
from . import facts
from .acceptance import final_selection
from .delivery import recover, signed_status


def preflight(work, call):
    args = call.params
    if work.assignment or work.data["status"] != "active":
        return None
    explicit = args["deliver"] or args["delivery"]
    if not explicit and not (args["brief"] and "finish" in work.permissions):
        return None
    try:
        selection = final_selection(work, args["deliver"], args["delivery"])
        return work.model.assess(work, selection)
    except ValueError as exc:
        if explicit:
            raise
        return {"gaps": [str(exc)]}


def resumed(work, args, result):
    for key in result["pending"]:
        recover(work.store, key)
    return status(work.store.load(), args)


def status_details(work, call, report, accepted):
    state = work.state
    info = {
        **overview(work, work.model.context(work)), "accepted": sorted(accepted),
        "native": work.state["native"], "decisions": state["decisions"], "assignments": state["assignments"],
        "main_history": work.data["main_history"], "replies": state["replies"], "evidence": state["evidence"],
        "completion": state.get("completion"), "deliver": state.get("deliver", []),
        "delivery": state.get("delivery"), "deliveries": state["deliveries"],
    }
    bound = {session for session in report["pending_assignments"].values() if session}
    if call.action == "resume" and (call.params["live_session"] or call.params["no_live_sessions"]):
        live = set(call.params["live_session"])
        info.update(live_sessions=sorted(bound & live), unconfirmed_sessions=sorted(bound - live))
    elif bound:
        info["verify_sessions"] = sorted(bound)
    return info


def status(work_item, call):
    args = call.params
    check = preflight(work_item, call) if call.action == "status" else None
    if work_item.assignment:
        if call.action == "status" and args["brief"] and not args["delivery"] and not args["deliver"]:
            return work_item.response(**work_item.model.context(work_item, brief=True))
        raise PermissionDenied("only brief status is available for this assignment")
    resume = call.action == "resume"
    report = facts.diagnostics(work_item)
    accepted = [key for key, item in report["assignment_progress"].items() if item["progress"] == "accepted"]
    if not resume and args["brief"]:
        info = {
            "architecture": work_item.model.name,
            "accepted_count": len(accepted),
            "ready": None,
            "gaps": check["gaps"] if check else [],
        }
    else:
        info = status_details(work_item, call, report, accepted)
    if check and (args["deliver"] or args["delivery"]):
        info.update(check)
    signed_status(work_item, call, info, resume)
    return work_item.response(**report, **info)
