"""Read-only status, historical projections and finish preflight."""

from copy import deepcopy

from ...kernel.contracts import Request
from ...kernel.errors import PermissionDenied
from ...kernel.runtime import evaluate
from ..delegation.context import context
from ..delivery import signed_status
from ..evidence import facts


def preflight(work, call):
    args = call.params
    if call.stage or work.assignment or work.data["status"] != "active":
        return None
    explicit = args["deliver"] or args["delivery"]
    if not explicit and not (args["brief"] and "finish" in work.permissions):
        return None
    # Keep proposed closures out of the status response.
    draft = work.store.from_snapshot(deepcopy(work.data), work.model)
    draft.artifacts.files = work.artifacts.files
    finish = Request("finish", {"deliver": args["deliver"], "delivery": args["delivery"]})
    try:
        check = evaluate(draft, finish, check=True)
    except ValueError as exc:
        if explicit:
            raise
        return {"gaps": [str(exc)]}
    header = work.response()
    return {key: value for key, value in check.items() if key not in header}


def resumed(work, args, result):
    for key in result["pending"]:
        from ..delivery.transactions import recover

        recover(work.store, key)
    return status(work.store.load(), args)


def historical_status(work, call):
    if call.params["delivery"] or call.params["deliver"]:
        raise ValueError("delivery preflight uses the current stage")
    stage = work.data["stages"][call.stage]
    if call.params["brief"]:
        return work.response(stage=stage)
    team = work.ext("delegation")
    return work.response(
        stage=stage,
        evidence=[row for row in work.ext("evidence")["evidence"] if row["stage"] == call.stage],
        decisions=[row for row in team["decisions"] if row["stage"] == call.stage],
        replies={key: row for key, row in team["replies"].items() if row["stage"] == call.stage},
    )


def status_details(work, call, report, accepted):
    team = work.ext("delegation")
    delivery = work.ext("delivery")
    evidence = work.ext("evidence")
    info = {
        **context(work), "stages": work.data["stages"], "accepted": sorted(accepted),
        "native": work.ext("native_sync")["native"], "decisions": team["decisions"], "assignments": team["assignments"],
        "main_history": team["main_history"], "replies": team["replies"], "evidence": evidence["evidence"],
        "completion": evidence.get("completion"), "deliver": delivery.get("deliver", []),
        "delivery": delivery.get("delivery"), "deliveries": delivery["deliveries"],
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
            return work_item.response(**context(work_item, brief=True))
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
