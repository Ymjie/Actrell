"""Read-only status, historical projections and finish preflight."""

from ....kernel.interfaces import overview
from . import facts
from .acceptance import final_selection
from .delivery import recover, signed_status


def preflight(work, call):
    args = call.params
    if work.data["status"] != "active":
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


def status_details(work):
    state = work.state
    return {
        **overview(work),
        "native": state["native"], "decisions": state["decisions"],
        "main_history": work.data["main_history"], "evidence": state["evidence"],
        "completion": state.get("completion"), "deliver": state.get("deliver", []),
        "delivery": state.get("delivery"), "deliveries": state["deliveries"],
    }


def status(work_item, call):
    args = call.params
    check = preflight(work_item, call) if call.action == "status" else None
    resume = call.action == "resume"
    report = facts.diagnostics(work_item)
    if not resume and args["brief"]:
        info = {
            "architecture": work_item.model.name,
            "ready": None,
            "gaps": check["gaps"] if check else [],
        }
    else:
        info = status_details(work_item)
    if check and (args["deliver"] or args["delivery"]):
        info.update(check)
    signed_status(work_item, call, info, resume)
    return work_item.response(**report, **info)
