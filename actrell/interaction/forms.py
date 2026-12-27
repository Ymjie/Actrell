"""Project a validated contract into reusable values and separate instructions."""


def requirement(spec):
    constraints = {key: value for key, value in spec.items() if key not in ("required", "default")}
    if not constraints:
        return "value"
    if constraints.keys() == {"type"}:
        return constraints["type"]
    return constraints


def shape(spec):
    """Small, non-literal outline for optional compound fields."""
    if "fields" in spec:
        return {name if child["required"] else name + "?": shape(child)
                for name, child in spec["fields"].items()}
    if "items" in spec:
        return [shape(spec["items"])]
    if "anyOf" in spec:
        return {"anyOf": [shape(choice) for choice in spec["anyOf"]]}
    if "enum" in spec:
        return {"enum": spec["enum"]}
    return spec.get("type", "value")


def optional_shapes(fields):
    return {name: shape(spec) for name, spec in fields.items() if not spec["required"] and
            ("fields" in spec or "items" in spec or "enum" in spec or "anyOf" in spec)}


def form(fields, retained=None, *, key="template"):
    """Keep literals out of the instruction tree, including inside repaired rows."""
    optional = []
    missing = object()

    def slot(spec, saved, path):
        if "value" in saved:
            return saved["value"], None
        if len(spec.get("enum", ())) == 1:
            return spec["enum"][0], None
        if "enum" in spec:
            return missing, requirement(spec)
        if "fields" in spec:
            return collect(spec["fields"], saved.get("fields", {}), path + ".")
        if "properties" in saved:
            entries = saved["properties"]
            mapping = {name: spec["additionalProperties"] for name in entries}
            return collect(mapping, entries, path + ".")
        if "items" in saved:
            values = []
            pending = {}
            for index, row in enumerate(saved["items"]):
                value, need = slot(spec["items"], row, f"{path}[{index}]")
                values.append(None if value is missing else value)
                if need:
                    pending[str(index)] = need
            return values, pending
        return missing, requirement(spec)

    def collect(specs, saved, prefix):
        values, pending = {}, {}
        for name, spec in specs.items():
            if not spec.get("required", True) and name not in saved:
                optional.append(prefix + name)
                continue
            value, need = slot(spec, saved.get(name, {}), prefix + name)
            if value is not missing:
                values[name] = value
            if need:
                pending[name] = need
        return values, pending

    values, pending = collect(fields, retained or {}, "")
    result = {key: values}
    if pending:
        result["fill"] = pending
    if optional:
        result["optional"] = optional
        if key != "actions" and (outlines := optional_shapes(fields)):
            result["shapes"] = outlines
    return result
