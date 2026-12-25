"""Review records and final selection of the implementing members' work."""

from ...kernel import Field, action
from .api import REQUIRED
from .lib import acceptance, delegation, facts, rules


@action(group="复核", roles=("reviewer",), params={"basis": REQUIRED})
def baseline(work, call):
    """记录对原件的独立初判。"""
    result = rules.baseline(work, call.params["basis"])
    work.state["baselines"][work.actor.id] = result
    return work.record(call.action, result)


@action(group="复核", feature="delegation", params={"assignment": REQUIRED, "input": Field(required=True, repeat=True)})
def grant_input(work, call):
    """初判完成后授权复核者读取指定版本。"""
    key = call.params["assignment"]
    granted = delegation.grant_inputs(work, key, rules.grant(work, call.params))
    if granted["refs"]:
        work.state["grants"].append(granted)
    return work.record(call.action, {"assignment": key, "granted": granted["refs"]})


@action(group="复核", name="review", roles=("reviewer",), require_any=("ref", "criterion"), params={
    "ref": Field(repeat=True, excludes=("criterion",), description="granted version to review"),
    "criterion": Field(requires=("evidence_id",), description="exact criterion for a text judgment"),
    "evidence_id": Field(requires=("criterion",), description="current evidence for the criterion"),
    "verdict": Field(required=True, choices=("pass", "fail", "uncertain")),
    "basis": REQUIRED,
})
def submit(work, call):
    """提交针对版本或验收条件的复核结论。"""
    result = rules.review(work, call.params)
    if "criterion" in result:
        work.state["criterion_reviews"].setdefault(work.actor.id, {})[result["criterion"]] = result
    else:
        work.state["reviews"].setdefault(work.actor.id, {}).update(rules.file_reviews(work, result))
    return work.record(call.action, result)


@action(group="复核", mode="read", params={"assignment": Field(), "brief": Field("flag", default=False)})
def receipts(work, call):
    """查看复核记录和有效性。"""
    return rules.receipts(work, call)


def assess(work, selection):
    members = facts.accepted_members(work)
    result = {"gaps": [], "receipts": list(members)}
    if not members:
        result["gaps"].append("delegation needs a current accepted implementation receipt")
    outputs = {ref for key in members for ref in facts.accepted_refs(work, key)}
    if outputs and not selection.deliver:
        result["gaps"].append("select the final member artifact for delivery")
    for ref in selection.deliver:
        if ref not in outputs:
            result["gaps"].append(f"{ref}: use an accepted member output")
    required = work.architecture["features"]
    if rules.REVIEW.intersection(required):
        rules.require_reviews(work, selection, result)
    return acceptance.evaluate(work, selection, **result)
