"""Derive one JSON contract for discovery and validation from a Python signature."""

import inspect
from dataclasses import dataclass
from types import UnionType
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

from .errors import DeclarationError, InvalidRequest
from .values import plain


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


def validate(value, spec, path):
    if "anyOf" in spec:
        for choice in spec["anyOf"]:
            try:
                validate(value, choice, path)
                return
            except InvalidRequest:
                continue
        raise InvalidRequest(f"expected one of {spec['anyOf']}", field=path)
    if "enum" in spec and not any(type(value) is type(v) and value == v for v in spec["enum"]):
        raise InvalidRequest(f"expected one of {spec['enum']}", field=path)
    kind = spec.get("type")
    if kind and TYPES[type(value)] != kind and not (kind == "number" and type(value) is int):
        raise InvalidRequest(f"expected {kind}", field=path)
    if "items" in spec:
        for index, item in enumerate(value):
            validate(item, spec["items"], f"{path}[{index}]")
    if "additionalProperties" in spec:
        for key, item in value.items():
            validate(item, spec["additionalProperties"], f"{path}.{key}")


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


def parse(fields, params):
    try:
        params = plain({} if params is None else params)
    except ValueError as error:
        raise InvalidRequest(str(error)) from error
    if not isinstance(params, dict):
        raise InvalidRequest("expected a parameter object")
    for key in params:
        if key not in fields:
            raise InvalidRequest("unknown parameter", field=key)
    for key, spec in fields.items():
        if key not in params:
            if spec["required"]:
                raise InvalidRequest("required", field=key)
            params[key] = plain(spec["default"])
        validate(params[key], spec, key)
    return params
