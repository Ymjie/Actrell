"""Translate field contracts to JSON Schema without rewriting literal defaults or enums."""


def object_schema(fields):
    return {
        "type": "object",
        "properties": {name: field_schema(spec) for name, spec in fields.items()},
        "required": [name for name, spec in fields.items() if spec["required"]],
        "additionalProperties": False,
    }


def field_schema(spec):
    result = {key: value for key, value in spec.items() if key not in ("required", "fields")}
    if "fields" in spec:
        result.update(object_schema(spec["fields"]))
    for key in ("items", "additionalProperties"):
        if key in spec:
            result[key] = field_schema(spec[key])
    if "anyOf" in spec:
        result["anyOf"] = [field_schema(option) for option in spec["anyOf"]]
    if spec.get("type") == "reference":
        result.update(type="string", minLength=1, format="actrell-reference")
    return result
