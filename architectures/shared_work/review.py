"""Review submissions and shared-work exit conditions."""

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
    result = {"gaps": [], "receipts": []}
    if "delegation" in work.stage["features"]:
        result["receipts"] = facts.accepted_members(work)
        if not result["receipts"]:
            result["gaps"].append("delegation needs a current accepted implementation receipt")
    required = work.stage["stage_requirements" if selection.phase == "exit" else "features"]
    if rules.REVIEW.intersection(required):
        rules.require_reviews(work, selection, result)
    for item in work.state["board"]["items"].values():
        if item["state"] != "done" and (item["kind"] == "challenge" or item["owner"]):
            result["gaps"].append(f"unresolved {item['kind']}: {item['id']}")
    return acceptance.evaluate(work, selection, **result)
