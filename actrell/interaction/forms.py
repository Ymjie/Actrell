"""Build editable examples from the effective field map returned by the kernel."""

from ..kernel.facts import proposal_contract
from .schema import object_schema


def template(fields, retained=None):
    retained = retained or {}

    def slot(spec, saved):
        if "value" in saved:
            return saved["value"]
        if "enum" in spec:
            return spec["enum"][0]
        if "anyOf" in spec:
            return slot(spec["anyOf"][0], {})
        if "fields" in spec:
            return template(spec["fields"], saved.get("fields"))
        if "properties" in saved:
            return {key: slot(spec["additionalProperties"], item) for key, item in saved["properties"].items()}
        if "items" in spec:
            if "items" in saved:
                return [slot(spec["items"], item) for item in saved["items"]]
            count = min(max(1, spec.get("minItems", 1)), spec.get("maxItems", 5), 5)
            return [slot(spec["items"], {}) for _ in range(count)]
        return "<" + spec.get("type", "value") + ">"

    return {name: slot(field, retained.get(name, {})) for name, field in fields.items()
            if field["required"] or name in retained}


def describe(guide, group, fields):
    for name, field in fields.items():
        key = f"field.{group}.{name}"
        if key not in guide.sections:
            if name in ("inputs", "submission"):
                key = "field.fields"
            elif group != "definition":
                key = "field.meta." + name
        if key in guide.sections:
            field.setdefault("description", guide.text(key))


def judgment(guide, item):
    data = {"name": item["name"], "action": "satisfy", "version": item["version"],
            "reason": item.get("reason", guide.text("form.judgment")),
            "results": item.get("results", [guide.text("form.result")])}
    if item["submission"]:
        data["judgment"] = template(item["submission"], item.get("answers"))
    return {"obligation": data}


def proposal(guide, form):
    intent = form["intent"]
    sample = template(form["fields"])
    kinds = form.get("available_kinds", [])
    if intent == "work" and len(kinds) == 1:
        sample["kind"] = kinds[0]
    actors = form.get("authorized")
    if actors is True and intent in ("role", "delivery"):
        sample["by"] = guide.text("form.actor")
    if isinstance(actors, list) and actors:
        sample["by"] = actors[0] if len(actors) == 1 else guide.text("form.actor")
    if intent == "role" and "version" not in form:
        sample["duties"] = guide.text("form.duties")
    if "version" in form:
        sample["version"] = form["version"]
    form["description"] = guide.text("operation." + intent)
    wrapper = form["wrapper"]
    form["template"] = {wrapper: sample} if wrapper else sample
    if not wrapper:
        form.update(usage=guide.text("form.work"), fields_guide=guide.text("field.fields"))
    else:
        form["usage"] = guide.text("form.change", intent=intent)
        if intent != "delivery":
            sample["reason"] = guide.text("form.reason")
    if intent == "obligation":
        form["usage"] += guide.text("form.obligation")
        form["satisfy_templates"] = {}
        for row in form.pop("pending"):
            example = judgment(guide, row)
            if "by" in sample:
                example["obligation"]["by"] = sample["by"]
            form["satisfy_templates"][row["name"]] = example
    values = form.pop("values", {})
    if "judgment" in form:
        row = {"name": values["name"], "version": form["version"], "submission": form["judgment"],
               "answers": form["answers"]}
        if "by" in sample:
            values.setdefault("by", sample["by"])
        form["template"] = judgment(guide, row)
        sample = form["template"][intent]
    sample.update(values)
    return form


def field_type(field):
    if "anyOf" in field:
        return "|".join(field_type(choice) for choice in field["anyOf"])
    if "items" in field:
        return field_type(field["items"]) + "[]"
    return field["type"]


def compact(guide, intent, options):
    form = proposal(guide, {**proposal_contract(intent), **options})
    row = {"ref": "contracts/propose/" + intent, "template": form["template"]}
    if intent == "work":
        row["optional"] = {key: field_type(field) for key, field in form["fields"].items() if not field["required"]}
    if intent == "role":
        row["optional"] = {key: field_type(form["fields"][key]) for key in ("participants", "kinds", "submission")}
    if intent == "obligation":
        pending = options["pending"][0]
        row["template"] = form["satisfy_templates"][pending["name"]]
        assign = {key: value for key, value in row["template"][intent].items()
                  if key in ("by", "name", "version")}
        assign.update(action="assign", reason=guide.text("form.reason"), works=[guide.text("form.work_ref")])
        row["assign"] = {intent: assign}
    for key in ("authorized", "approval", "available_kinds", "automatic", "current_results", "reviews"):
        if form.get(key) and form[key] is not True:
            row[key] = form[key]
    return row


def claim(guide, row):
    members = row.get("participants", [])
    actor = members[0] if len(members) == 1 else guide.text(
        "form.reviewer" if row["kind"] == "review" else "form.participant")
    return {**row, "template": {"work_id": row["work_id"], "by": actor}}


def operation(guide, form):
    command = form["operation"]
    if command == "propose":
        proposal(guide, form)
        fields = form.pop("fields")
        describe(guide, form["intent"], fields)
        if isinstance(form.get("authorized"), list):
            fields["by"] = {"type": "string", "enum": form["authorized"], "required": True}
        if "version" in form:
            fields["version"] = {"type": "integer", "enum": [form["version"]], "required": True}
        if form["wrapper"]:
            fields = {form["wrapper"]: {"type": "object", "required": True, "fields": fields}}
        form["proposal_schema"] = object_schema(fields)
        return form
    form["command"] = guide.text("form." + command)
    if command == "claim":
        form["claimable"] = [claim(guide, row) for row in form["claimable"]]
    if command == "submit":
        form["controls"] = guide.text("form.controls")
    return form
