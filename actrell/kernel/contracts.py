"""Validate and combine declarative JSON contracts."""

from dataclasses import dataclass

from .errors import InvalidRequest
from .values import canonical, plain


@dataclass(frozen=True, slots=True)
class ExecutionOptions:
    request_id: str | None = None
    expected_revision: int | None = None
    check: bool = False
    view_id: str | None = None
    full: bool = False
    credential: str | None = None
    task_id: str | None = None

    def __post_init__(self):
        key = self.request_id
        if key is not None and (not isinstance(key, str) or not key.strip()):
            raise InvalidRequest("expected a nonempty string", field="request_id")
        revision = self.expected_revision
        if revision is not None and (type(revision) is not int or revision < 0):
            raise InvalidRequest("expected a nonnegative integer", field="expected_revision")
        if self.view_id is not None and (not isinstance(self.view_id, str) or not self.view_id):
            raise InvalidRequest("expected a view ID", field="view_id")
        if self.task_id is not None and (not isinstance(self.task_id, str) or not self.task_id):
            raise InvalidRequest("expected a task ID", field="task_id")
        if type(self.full) is not bool:
            raise InvalidRequest("expected a boolean", field="full")
        if type(self.check) is not bool:
            raise InvalidRequest("expected a boolean", field="check")


TYPES = {str: "string", int: "integer", float: "number", bool: "boolean",
         list: "array", dict: "object", type(None): "null"}


BOUNDS = {"array": ("minItems", "maxItems"), "string": ("minLength", "maxLength"),
          "integer": ("minimum", "maximum"), "number": ("minimum", "maximum")}


def typed_branch(spec, value):
    """Preserve the local error path when only one alternative accepts this JSON type."""
    kind = TYPES.get(type(value))
    matches = [choice for choice in spec["anyOf"] if choice.get("type") in (None, kind)
               or (kind == "integer" and choice.get("type") == "number")]
    return matches[0] if len(matches) == 1 else spec


def validate(value, spec, path):
    if "anyOf" in spec:
        spec = typed_branch(spec, value)
    if "anyOf" in spec:
        for choice in spec["anyOf"]:
            try:
                return validate(value, choice, path)
            except InvalidRequest:
                continue
        raise InvalidRequest(f"expected one of {spec['anyOf']}", field=path)
    if "enum" in spec and not any(canonical(value) == canonical(v) for v in spec["enum"]):
        raise InvalidRequest(f"expected one of {spec['enum']}", field=path, code="field.enum",
                             expected=spec["enum"], actual=value)
    kind = spec.get("type")
    if kind and TYPES[type(value)] != kind and not (kind == "number" and type(value) is int):
        raise InvalidRequest(f"expected {kind}", field=path, code="field.type",
                             expected=kind, actual=TYPES[type(value)], value=value)
    if kind in BOUNDS:
        lower, upper = BOUNDS[kind]
        size = value if lower == "minimum" else len(value)
        if lower in spec and size < spec[lower]:
            raise InvalidRequest(f"{lower} is {spec[lower]}", field=path, code="field.bound",
                                 bound=lower, expected=spec[lower], actual=size)
        if upper in spec and size > spec[upper]:
            raise InvalidRequest(f"{upper} is {spec[upper]}", field=path, code="field.bound",
                                 bound=upper, expected=spec[upper], actual=size)
    if "items" in spec:
        value = [validate(item, spec["items"], f"{path}[{index}]") for index, item in enumerate(value)]
    if spec.get("uniqueItems") and len({canonical(item) for item in value}) != len(value):
        raise InvalidRequest("expected distinct items", field=path)
    if "fields" in spec:
        return parse(spec["fields"], value, prefix=path + ".")
    if "additionalProperties" in spec:
        return {key: validate(item, spec["additionalProperties"], f"{path}.{key}")
                for key, item in value.items()}
    return value


def _field(spec, path, named=False):
    if not isinstance(spec, dict):
        raise InvalidRequest("expected a field specification", field=path)
    kind = spec.get("type")
    allowed = {"description", "type", "enum", "anyOf"}
    if named:
        allowed.update(("default", "required"))
        required = spec.setdefault("required", "default" not in spec)
        if type(required) is not bool or (required and "default" in spec):
            raise InvalidRequest("invalid required/default pair", field=path)
    if "type" in spec and kind not in TYPES.values():
        raise InvalidRequest("unsupported field type", field=path)
    if not isinstance(spec.get("description", ""), str):
        raise InvalidRequest("expected a description", field=path)
    if "enum" in spec and (not isinstance(spec["enum"], list) or not spec["enum"]):
        raise InvalidRequest("expected a nonempty enum", field=path)
    if "anyOf" in spec:
        choices = spec["anyOf"]
        if kind or "enum" in spec or not isinstance(choices, list) or not choices:
            raise InvalidRequest("expected separate anyOf alternatives", field=path)
        for i, option in enumerate(choices):
            _field(option, f"{path}.anyOf[{i}]")
    if kind in BOUNDS:
        lower, upper = BOUNDS[kind]
        allowed.update((lower, upper))
        for key in (lower, upper):
            if key in spec:
                bound = spec[key]
                if type(bound) not in (int, float) or (lower != "minimum" and (type(bound) is not int or bound < 0)):
                    raise InvalidRequest(f"invalid {key}", field=path)
        if lower in spec and upper in spec and spec[lower] > spec[upper]:
            raise InvalidRequest("inverted bounds", field=path)
    if kind == "array":
        allowed.add("uniqueItems")
        if type(spec.get("uniqueItems", False)) is not bool:
            raise InvalidRequest("expected boolean uniqueItems", field=path)
    if kind == "array" and "items" in spec:
        allowed.add("items")
        _field(spec["items"], path + "[]")
    if kind == "object":
        if "fields" in spec:
            allowed.add("fields")
            _fields(spec["fields"], path + ".")
        elif "additionalProperties" in spec:
            allowed.add("additionalProperties")
            _field(spec["additionalProperties"], path + ".*")
    for key in spec.keys() - allowed:
        raise InvalidRequest("unknown constraint", field=f"{path}.{key}")
    for option in spec.get("enum", []):
        validate(option, spec, path)
    if "default" in spec:
        spec["default"] = validate(spec["default"], spec, path)


def _fields(fields, prefix):
    if not isinstance(fields, dict):
        raise InvalidRequest("expected a field map", field=prefix.rstrip("."))
    for name, spec in fields.items():
        if not name.strip():
            raise InvalidRequest("empty field name", field=prefix)
        _field(spec, prefix + name, named=True)


def contract(base, *, prefix=""):
    fields = plain(base)
    _fields(fields, prefix)
    return fields


def retained_fields(fields, params, error, *, prefix=""):
    """Preserve validated subtrees, including siblings of a rejected array element."""
    if not isinstance(params, dict):
        return {}
    rejected = error.field or ""

    def retain(spec, value, path):
        if path == rejected:
            return {}
        # A constraint hook may reject a leaf even when its type is correct.
        if not rejected.startswith((path + ".", path + "[")):
            try:
                return {"value": validate(plain(value), spec, path)}
            except ValueError:
                pass
        if "anyOf" in spec:
            choice = typed_branch(spec, value)
            if choice is not spec:
                return {"choice": choice, **retain(choice, value, path)}
        if "fields" in spec and isinstance(value, dict):
            return {"fields": collect(spec["fields"], value, path + ".")}
        if "items" in spec and isinstance(value, (list, tuple)):
            return {"items": [retain(spec["items"], item, f"{path}[{i}]") for i, item in enumerate(value)]}
        if "additionalProperties" in spec and isinstance(value, dict):
            return {"properties": {key: retain(spec["additionalProperties"], item, f"{path}.{key}")
                                   for key, item in value.items() if isinstance(key, str)}}
        return {}

    def collect(schema, data, base):
        return {key: retain(spec, data[key], base + key) for key, spec in schema.items() if key in data}

    return collect(fields, params, prefix)


def parse(fields, params, *, prefix=""):
    try:
        params = plain({} if params is None else params)
    except ValueError as error:
        raise InvalidRequest(str(error)) from error
    if not isinstance(params, dict):
        raise InvalidRequest("expected a parameter object")
    for key in params:
        if key not in fields:
            raise InvalidRequest("unknown parameter", field=prefix + key, code="field.unknown", allowed=list(fields))
    for key, spec in fields.items():
        if key not in params:
            if spec["required"]:
                raise InvalidRequest("required", field=prefix + key, code="field.required", expected=spec)
            if "default" not in spec:
                continue
            params[key] = plain(spec["default"])
        params[key] = validate(params[key], spec, prefix + key)
    return params
