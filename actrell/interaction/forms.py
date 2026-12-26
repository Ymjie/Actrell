"""Build editable examples from the effective field map returned by the kernel."""


from .schema import object_schema


def template(fields):
    def slot(spec):
        if "enum" in spec:
            return spec["enum"][0]
        if "anyOf" in spec:
            return slot(spec["anyOf"][0])
        if "fields" in spec:
            return template(spec["fields"])
        if "items" in spec:
            count = min(max(1, spec.get("minItems", 1)), spec.get("maxItems", 5), 5)
            return [slot(spec["items"]) for _ in range(count)]
        return "<" + spec.get("type", "value") + ">"

    return {name: slot(field) for name, field in fields.items() if field["required"]}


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
        data["judgment"] = template(item["submission"])
    return {"obligation": data}


def proposal(guide, form):
    intent = form["intent"]
    describe(guide, intent, form["fields"])
    sample = template(form["fields"])
    actors = form.get("authorized")
    if isinstance(actors, list) and actors:
        sample["by"] = actors[0]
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
        row = {"name": values["name"], "version": form["version"], "submission": form["judgment"]}
        if "by" in sample:
            values.setdefault("by", sample["by"])
        form["template"] = judgment(guide, row)
        sample = form["template"][intent]
        if "judgment" in sample:
            sample["judgment"].update(form["answers"])
    sample.update(values)
    return form


def operation(guide, form):
    command = form["operation"]
    if command == "propose":
        proposal(guide, form)
        fields = form.pop("fields")
        if isinstance(form.get("authorized"), list):
            fields["by"] = {"type": "string", "enum": form["authorized"], "required": True}
        if "version" in form:
            fields["version"] = {"type": "integer", "enum": [form["version"]], "required": True}
        if form["wrapper"]:
            fields = {form["wrapper"]: {"type": "object", "required": True, "fields": fields}}
        form["proposal_schema"] = object_schema(fields)
        return form
    form["command"] = guide.text("form." + command)
    if command == "submit":
        form["controls"] = guide.text("form.controls")
    return form
