"""Build editable examples from the effective field map returned by the kernel."""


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
    for key in ("available_roles", "available_kinds", "current_results", "pending"):
        if key in form and len(form[key]) > 20:
            form[key + "_count"] = len(form[key])
            form[key] = form[key][:20]
    for key in ("versions", "automatic"):
        if key in form and len(form[key]) > 20:
            form[key + "_count"] = len(form[key])
            form[key] = dict(list(form[key].items())[:20])
    sample = template(form["fields"])
    actors = form.get("authorized")
    if isinstance(actors, list) and actors:
        sample["by"] = actors[0]
    if intent == "role":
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
    return form


def operation(guide, form):
    command = form["operation"]
    if command == "propose":
        return proposal(guide, form)
    form["command"] = guide.text("form." + command)
    if command == "submit":
        form["controls"] = guide.text("form.controls")
    return form
