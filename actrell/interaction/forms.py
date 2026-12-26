"""Build editable examples from the effective field map returned by the kernel."""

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
