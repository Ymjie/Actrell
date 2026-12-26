"""Validate and combine signature-derived and host-declared JSON contracts."""

import inspect
from dataclasses import dataclass
from types import UnionType
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

from .errors import DeclarationError, InvalidRequest
from .values import canonical, plain


@dataclass(frozen=True, slots=True)
class ExecutionOptions:
    request_id: str | None = None
    expected_revision: int | None = None
    check: bool = False

    def __post_init__(self):
        key = self.request_id
        if key is not None and (not isinstance(key, str) or not key.strip()):
            raise InvalidRequest("expected a nonempty string", field="request_id")
        revision = self.expected_revision
        if revision is not None and (type(revision) is not int or revision < 0):
            raise InvalidRequest("expected a nonnegative integer", field="expected_revision")
        if type(self.check) is not bool:
            raise InvalidRequest("expected a boolean", field="check")


TYPES = {str: "string", int: "integer", float: "number", bool: "boolean",
         list: "array", dict: "object", type(None): "null"}


def schema(annotation):
    if annotation is Any or annotation is inspect.Parameter.empty:
        return {}
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin in (Union, UnionType):
        return {"anyOf": [schema(item) for item in args]}
    if origin is Literal:
        return {"enum": plain(args)}
    if origin is list and not args:
        return {"type": "array"}
    if origin is dict and not args:
        return {"type": "object"}
    if origin is list:
        return {"type": "array", "items": schema(args[0])}
    if origin is dict and args[0] is str:
        return {"type": "object", "additionalProperties": schema(args[1])}
    if annotation in TYPES:
        return {"type": TYPES[annotation]}
    raise DeclarationError(f"unsupported annotation: {annotation!r}")


BOUNDS = {"array": ("minItems", "maxItems"), "string": ("minLength", "maxLength"),
          "integer": ("minimum", "maximum"), "number": ("minimum", "maximum")}


def validate(value, spec, path, resolve=None):
    if "anyOf" in spec:
        for choice in spec["anyOf"]:
            try:
                return validate(value, choice, path, resolve)
            except InvalidRequest:
                continue
        raise InvalidRequest(f"expected one of {spec['anyOf']}", field=path)
    if "enum" in spec and not any(canonical(value) == canonical(v) for v in spec["enum"]):
        raise InvalidRequest(f"expected one of {spec['enum']}", field=path)
    kind = spec.get("type")
    if kind == "reference":
        if not isinstance(value, str) or not value.strip() or (resolve and not resolve(value)):
            raise InvalidRequest(f"unknown or stale reference: {value}", field=path)
        return value
    if kind and TYPES[type(value)] != kind and not (kind == "number" and type(value) is int):
        raise InvalidRequest(f"expected {kind}", field=path)
    if kind in BOUNDS:
        lower, upper = BOUNDS[kind]
        size = value if lower == "minimum" else len(value)
        if lower in spec and size < spec[lower]:
            raise InvalidRequest(f"{lower} is {spec[lower]}", field=path)
        if upper in spec and size > spec[upper]:
            raise InvalidRequest(f"{upper} is {spec[upper]}", field=path)
    if "items" in spec:
        return [validate(item, spec["items"], f"{path}[{index}]", resolve) for index, item in enumerate(value)]
    if "fields" in spec:
        return parse(spec["fields"], value, prefix=path + ".", resolve=resolve)
    if "additionalProperties" in spec:
        return {key: validate(item, spec["additionalProperties"], f"{path}.{key}", resolve)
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
    if "type" in spec and kind not in (*TYPES.values(), "reference"):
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


def contract(base, extra=None, *, bind=None):
    """Return validated public fields, excluding values supplied by the runtime."""
    fields = plain(base)
    additional = plain({} if extra is None else extra)
    _fields(fields, "")
    _fields(additional, "submission.")
    for name, spec in additional.items():
        if name in fields and canonical(fields[name]) != canonical(spec):
            raise InvalidRequest("conflicts with the base contract", field=name)
        fields[name] = spec
    for name, value in plain(bind or {}).items():
        if name not in fields:
            raise DeclarationError(f"cannot bind unknown field {name}")
        validate(value, fields.pop(name), name)
    return fields


def parameters(function, *, with_state=False):
    if not callable(function) or inspect.iscoroutinefunction(function):
        raise DeclarationError("expected a synchronous function")
    params = list(inspect.signature(function).parameters.values())
    if with_state:
        if not params or params[0].kind not in (inspect.Parameter.POSITIONAL_ONLY,
                                               inspect.Parameter.POSITIONAL_OR_KEYWORD):
            raise DeclarationError(f"{function.__name__} must accept state first")
        params.pop(0)
    hints = get_type_hints(function)
    fields = {}
    for param in params:
        if param.kind not in (param.POSITIONAL_OR_KEYWORD, param.KEYWORD_ONLY):
            raise DeclarationError(f"expected a named parameter: {param.name}")
        spec = schema(hints.get(param.name, param.annotation))
        spec["required"] = param.default is inspect.Parameter.empty
        if not spec["required"]:
            spec["default"] = plain(param.default)
            validate(spec["default"], spec, param.name)
        fields[param.name] = spec
    return fields


def parse(fields, params, *, prefix="", resolve=None):
    try:
        params = plain({} if params is None else params)
    except ValueError as error:
        raise InvalidRequest(str(error)) from error
    if not isinstance(params, dict):
        raise InvalidRequest("expected a parameter object")
    for key in params:
        if key not in fields:
            raise InvalidRequest("unknown parameter", field=prefix + key)
    for key, spec in fields.items():
        if key not in params:
            if spec["required"]:
                raise InvalidRequest("required", field=prefix + key)
            if "default" not in spec:
                continue
            params[key] = plain(spec["default"])
        params[key] = validate(params[key], spec, prefix + key, resolve)
    return params


def template(fields):
    """An editable skeleton. Optional inputs can be omitted altogether."""
    def slot(spec):
        if "fields" in spec:
            return template(spec["fields"])
        if "items" in spec:
            return [slot(spec["items"])]
        return "<" + spec.get("type", "value") + ">"

    return {name: slot(field) for name, field in fields.items() if field["required"]}
