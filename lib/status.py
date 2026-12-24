"""Read-only status, historical projections and finish preflight."""

from ..kernel.errors import PermissionDenied
from . import facts
from .acceptance import final_selection
from .delivery import recover, signed_status


def preflight(work, call):
    args = call.params
    if call.stage or work.assignment or work.data["status"] != "active":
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


def historical_status(work, call):
    if call.params["delivery"] or call.params["deliver"]:
        raise ValueError("delivery preflight uses the current stage")
    stage = work.data["stages"][call.stage]
    if call.params["brief"]:
        return work.response(stage=stage)
    data = work.data
    return work.response(
        stage=stage,
        evidence=[row for row in work.data["evidence"] if row["stage"] == call.stage],
        decisions=[row for row in data["decisions"] if row["stage"] == call.stage],
        replies={key: row for key, row in data["replies"].items() if row["stage"] == call.stage},
    )


def status_details(work, call, report, accepted):
    data = work.data
    info = {
        **work.model.context(work), "stages": work.data["stages"], "accepted": sorted(accepted),
        "native": work.data["native"], "decisions": data["decisions"], "assignments": data["assignments"],
        "main_history": data["main_history"], "replies": data["replies"], "evidence": data["evidence"],
        "completion": data.get("completion"), "deliver": data.get("deliver", []),
        "delivery": data.get("delivery"), "deliveries": data["deliveries"],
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
    if not resume and call.stage:
        return historical_status(work_item, call)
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
        info = status_details(work_item, call, report, accepted)
    if check and (args["deliver"] or args["delivery"]):
        info.update(check)
    signed_status(work_item, call, info, resume)
    return work_item.response(**report, **info)
