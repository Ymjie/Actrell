"""Explain a rejection using its code, never by matching diagnostic text."""

from shlex import quote

from .context import explain
from .forms import judgment, proposal, template


def rejection(guide, failure, operation, instance=None, name=None):
    violation = failure["violation"]
    code = violation["code"]
    params = violation["parameters"]
    ref = violation.get("ref")
    message = failure["message"]
    hint = guide.text("hint." + failure["category"])
    if code in guide.sections:
        values = dict(params)
        if "gaps" in values:
            values["gaps"] = "；".join(explain(guide, gap) for gap in values["gaps"])
        message, _, specific = guide.text(code, ref=ref, **values).partition("\n\n")
        hint = specific or hint
    intent = params.get("intent")
    if code == "field.unknown" and intent == "work":
        hint = guide.text("form.work")
    if code == "proposal.shape" and intent and intent != "work":
        hint = guide.text("proposal.single", intent=intent)
    if code == "obligation.judgment_not_declared":
        failure["template"] = judgment(guide, params)
    elif "obligation" in params:
        failure["template"] = judgment(guide, params["obligation"])
    elif code == "activation.inputs":
        failure["template"] = template(params["inputs"])
    elif "form" in params:
        failure["template"] = proposal(guide, params.pop("form"))["template"]
    elif "fields" in params:
        sample = template(params["fields"])
        failure["template"] = {intent: sample} if params.get("wrapper") else sample
    if code == "architecture.trust_required":
        hint = guide.text("trust.guide", name=quote(ref), version=params["version"])
    if code in ("architecture.ambiguous", "architecture.missing"):
        failure["inspect"] = "architectures"
    elif name and operation in ("activate", "architectures", "compile", "definitions"):
        failure["inspect"] = guide.text("extraction.inspect", name=quote(str(name)))
    elif instance:
        if intent and operation == "propose":
            failure["inspect"] = guide.text("proposal.inspect", instance=instance, intent=intent)
        elif params.get("work_id"):
            failure["inspect"] = guide.text("claim.inspect", instance=instance, ref=params["work_id"])
        else:
            failure["inspect"] = guide.text("context.inspect", instance=instance)
    failure.update(message=message, hint=hint, interaction_version=guide.version,
                   errors=[{"field": violation["field"], "message": message}])
    return failure
