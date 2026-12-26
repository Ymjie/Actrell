"""Explain a rejection using its code, never by matching diagnostic text."""

from shlex import quote

from .context import explain
from .forms import proposal, template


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
    if "form" in params:
        form = proposal(guide, params.pop("form"))
        actors = form.get("authorized", True)
        if actors:
            failure["template"] = form["template"]
        if isinstance(actors, list):
            failure["authorized"] = actors
    elif "inputs" in params or "fields" in params:
        fields = params.pop("inputs" if "inputs" in params else "fields")
        failure["template"] = template(fields, params.pop("retained", {}))
    if code == "architecture.trust_required":
        hint = guide.text("trust.guide", name=quote(ref), version=params["version"])
    if code == "payload.too_large":
        return {**failure, "message": message, "hint": hint, "interaction_version": guide.version}
    if code in ("architecture.ambiguous", "architecture.missing"):
        failure["inspect"] = "architectures"
    elif name and code == "definition.basis":
        failure["inspect"] = "architectures " + quote(str(name)) + " --ref original"
    elif name and (operation == "definitions" or code.startswith("definition.")):
        failure["inspect"] = "definitions " + quote(str(name))
    elif name and operation == "activate" and "template" in failure:
        key = params.get("definition_id")
        failure["inspect"] = (f"definitions {quote(str(name))} --ref {quote(key)}" if key else
                              "architectures " + quote(str(name)))
    elif name and operation in ("activate", "architectures", "compile", "definitions"):
        failure["inspect"] = guide.text("extraction.inspect", name=quote(str(name)))
    elif instance:
        if intent and operation == "propose" and "template" in failure:
            failure["inspect"] = guide.text("proposal.inspect", instance=instance, intent=intent)
        elif code == "context.ref" and ref == "recent":
            failure["inspect"] = guide.text("claim.inspect", instance=instance, ref="results")
        elif params.get("work_id"):
            failure["inspect"] = guide.text("claim.inspect", instance=instance, ref=params["work_id"])
        else:
            failure["inspect"] = guide.text("context.inspect", instance=instance)
    failure.update(message=message, hint=hint, interaction_version=guide.version)
    return failure
