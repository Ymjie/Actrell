"""Review records and final selection of the implementing members' work."""

from ...lib import acceptance, delegation, facts
from .._shared import review as rules


def baseline(work, call):
    result = rules.baseline(work, call.params["basis"])
    work.state["baselines"][work.actor.id] = result
    return work.record(call.action, result)


def grant_input(work, call):
    key = call.params["assignment"]
    granted = delegation.grant_inputs(work, key, rules.grant(work, call.params))
    if granted["refs"]:
        work.state["grants"].append(granted)
    return work.record(call.action, {"assignment": key, "granted": granted["refs"]})


def submit(work, call):
    result = rules.review(work, call.params)
    if "criterion" in result:
        work.state["criterion_reviews"].setdefault(work.actor.id, {})[result["criterion"]] = result
    else:
        work.state["reviews"].setdefault(work.actor.id, {}).update(rules.file_reviews(work, result))
    return work.record(call.action, result)


def assess(work, selection):
    members = facts.accepted_members(work)
    result = {"gaps": [], "receipts": list(members)}
    if not members:
        result["gaps"].append("delegation needs a current accepted implementation receipt")
    if selection.phase != "exit":
        outputs = {ref for key in members for ref in facts.accepted_refs(work, key)}
        if outputs and not selection.deliver:
            result["gaps"].append("select the final member artifact for delivery")
        for ref in selection.deliver:
            if ref not in outputs:
                result["gaps"].append(f"{ref}: use an accepted member output from this stage")
    required = work.stage["stage_requirements" if selection.phase == "exit" else "features"]
    if rules.REVIEW.intersection(required):
        rules.require_reviews(work, selection, result)
    return acceptance.evaluate(work, selection, **result)
