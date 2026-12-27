"""A single recursive projection for input, action and repair contracts."""

import json


def constants(fields, values):
    """Fill only deterministic required leaves, never select a union branch."""
    if not isinstance(values, dict):
        return values
    result = dict(values)
    for key, spec in fields.items():
        if key not in result:
            if spec["required"] and len(spec.get("enum", [])) == 1:
                result[key] = spec["enum"][0]
        elif "fields" in spec:
            result[key] = constants(spec["fields"], result[key])
        elif "fields" in spec.get("items", {}) and isinstance(result[key], list):
            result[key] = [constants(spec["items"]["fields"], row) for row in result[key]]
    return result


def compact_fields(fields):
    result = {}
    for name, spec in fields.items():
        # Escape a literal trailing question mark, preserving arbitrary field names.
        key = name.replace("?", "??") + ("" if spec["required"] else "?")
        result[key] = shape(spec)
    return result


def shape(spec):
    kind = spec.get("type", "value")
    if "fields" in spec:
        base = compact_fields(spec["fields"])
    elif "additionalProperties" in spec:
        base = {"additionalProperties": shape(spec["additionalProperties"])}
    elif "items" in spec:
        base = [shape(spec["items"])]
    elif "anyOf" in spec:
        choices = [shape(child) for child in spec["anyOf"]]
        base = "|".join(choices) if all(isinstance(c, str) for c in choices) else {"anyOf": choices}
    elif "enum" in spec:
        choices = spec["enum"]
        if len(choices) == 1:
            base = "=" + json.dumps(choices[0], ensure_ascii=False)
        elif all(isinstance(c, str) and not set(c).intersection("|()=") for c in choices):
            base = "enum(" + "|".join(choices) + ")"
        else:
            base = {"enum": choices}
    else:
        base = kind
    info = {k: v for k, v in spec.items() if k not in (
        "required", "fields", "additionalProperties", "type", "items", "anyOf", "enum")}
    if not info:
        return base
    if info.keys() == {"default"} and isinstance(base, str):
        return base + "=" + json.dumps(info["default"], ensure_ascii=False)
    return {"type": base, **info}


def form(fields, retained=None, *, key="values"):
    """Keep validated literals separate from the missing leaves of a repair."""
    if retained is None:
        return {key: compact_fields(fields)}
    missing = object()

    def slot(spec, saved):
        if "value" in saved:
            return saved["value"], None
        spec = saved.get("choice", spec)
        if "fields" in spec:
            return collect(spec["fields"], saved.get("fields", {}))
        if "properties" in saved:
            entries = saved["properties"]
            return collect({name: spec["additionalProperties"] for name in entries}, entries)
        if "items" in saved:
            values, pending = [], {}
            for index, row in enumerate(saved["items"]):
                value, need = slot(spec["items"], row)
                values.append(None if value is missing else value)
                if need:
                    pending[str(index)] = need
            return values, pending
        return missing, shape(spec)

    def collect(specs, saved):
        values, pending = {}, {}
        for name, spec in specs.items():
            if not spec.get("required", True) and name not in saved:
                continue
            value, need = slot(spec, saved.get(name, {}))
            if value is not missing:
                values[name] = value
            if need:
                pending[name] = need
        return values, pending

    values, pending = collect(fields, retained)
    result = {key: values}
    if pending:
        result["need"] = pending
    return result
