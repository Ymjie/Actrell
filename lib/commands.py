"""Action contracts for request validation, dispatch and discovery."""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from dataclasses import field as default_field

from ..kernel.errors import InvalidRequest
from ..kernel.values import plain


@dataclass(frozen=True, slots=True)
class Request:
    action: str
    params: Mapping = default_field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Call:
    action: str
    params: dict
    request_id: str | None = None
    stage: str | None = None


@dataclass(frozen=True, slots=True)
class Field:
    type: str = "str"
    required: bool = False
    repeat: bool = False
    default: object = None
    choices: tuple = ()
    properties: Mapping[str, "Field"] | None = None
    requires: tuple = ()
    excludes: tuple = ()
    description: str = ""
    positional: bool = False
    item_name: str | None = None
    multiline: bool = False
    negative_name: str | None = None

    def describe(self):
        item = {"type": self.type, "required": self.required, "repeat": self.repeat}
        if not self.required:
            item["default"] = [] if self.repeat else self.default
        if self.choices:
            item["choices"] = list(self.choices)
        if self.properties:
            item["properties"] = {key: field.describe() for key, field in self.properties.items()}
        if self.requires:
            item["requires"] = list(self.requires)
        if self.excludes:
            item["excludes"] = list(self.excludes)
        for key in ("description", "positional", "item_name", "multiline", "negative_name"):
            if value := getattr(self, key):
                item[key] = value
        return item

    def value(self, raw):
        if self.type == "str" and isinstance(raw, str) and raw.strip():
            if self.choices and raw not in self.choices:
                raise ValueError(f"expected one of {self.choices}")
            return raw
        if self.type == "int" and type(raw) is int:
            return raw
        if self.type == "json":
            return plain(raw)
        if self.type == "flag" and type(raw) is bool:
            return raw
        if self.type == "number" and (type(raw) is int or type(raw) is float and math.isfinite(raw)):
            return raw
        if self.type == "object" and isinstance(raw, Mapping):
            return plain(raw)
        raise ValueError(f"expected {self.type}")

    def parse(self, raw, action, key):
        if self.repeat:
            if not isinstance(raw, (list, tuple)) or (self.required and not raw):
                raise ValueError("expected a nonempty list" if self.required else "expected a list")
            if self.properties:
                return [parse_fields(self.properties, action, item, prefix=f"{key}[{i}]")
                        for i, item in enumerate(raw)]
            return [self.value(item) for item in raw]
        if raw is None and not self.required and self.default is None:
            return None
        return self.value(raw)


def parse_fields(fields, action, params, *, index=None, prefix=None):
    def invalid(reason, key=None):
        path = f"{prefix}.{key}" if prefix and key is not None else prefix or key
        return InvalidRequest(reason, action=action, field=path, index=index)

    if not isinstance(params, Mapping):
        raise invalid("expected an object")
    for key in params:
        if key not in fields:
            raise invalid("unknown field", key)
    result = {}
    for key, field in fields.items():
        if key not in params and field.required:
            raise invalid("required", key)
        raw = params.get(key, [] if field.repeat else field.default)
        try:
            result[key] = field.parse(raw, action, key)
        except InvalidRequest:
            raise
        except ValueError as error:
            raise invalid(str(error), key) from error
        if not result[key]:
            continue
        for required in field.requires:
            if not params.get(required):
                raise invalid(f"required by {key}", required)
        for excluded in field.excludes:
            if params.get(excluded):
                raise invalid(f"cannot be combined with {excluded}", key)
    return result


@dataclass(frozen=True, slots=True)
class Command:
    mode: str
    handler: Callable | None
    fields: Mapping[str, Field]
    description: str = ""
    public: bool = False
    internal: bool = False
    feature: str | None = None
    recovery: bool = False
    any_status: bool = False
    history: bool = False
    required_options: tuple = ()
    require_any: tuple = ()
    # Eligible target IDs mapped to the extra input needed for each target.
    targets: Callable | None = None
    guard: Callable | None = None
    validate: Callable | None = None
    normalize_row: Callable | None = None

    @property
    def options(self):
        options = [] if self.mode == "create" else ["expected_revision"]
        if self.mode == "write":
            options.extend(("check", "request_id"))
        if self.history:
            options.append("stage")
        if self.mode != "create":
            options.append("instance_id")
        return options

    def validate_options(self, action, request_id, check, stage, revision):
        values = {"request_id": request_id, "check": True if check else None, "stage": stage,
                  "expected_revision": revision}
        for key, value in values.items():
            if value is not None and key not in self.options:
                message = "stage inspection is read-only" if key == "stage" else "unsupported execution option"
                raise InvalidRequest(message, action=action, field=key)
        for key in self.required_options:
            if values[key] is None and not (check and action == "transition"):
                raise InvalidRequest("required for commit", action=action, field=key)

    def describe(self):
        fields = {key: field.describe() for key, field in self.fields.items()}
        result = {"mode": self.mode, "params": fields, "options": self.options,
                  "required_options": list(self.required_options)}
        if self.description:
            result["description"] = self.description
        if self.require_any:
            result["require_any"] = list(self.require_any)
        if self.normalize_row:
            result["batch"] = {"field": "rows", "min_items": 1, "required_options": ["request_id"]}
        return result

    def normalize(self, request, request_id):
        action, params = request.action, request.params
        if not self.normalize_row:
            values = parse_fields(self.fields, action, params)
            if self.require_any and not any(values[key] for key in self.require_any):
                raise InvalidRequest(f"provide at least one of {', '.join(self.require_any)}",
                                     action=action, field=self.require_any[0])
            if self.validate:
                self.validate(action, values)
            return values
        if not isinstance(params, Mapping) or "rows" not in params:
            return {"rows": [parse_fields(self.fields, action, params)], "batch": False}
        rows = params["rows"]
        if len(params) != 1 or not isinstance(rows, (list, tuple)) or not rows:
            raise InvalidRequest("provide a nonempty list alone", action=action, field="rows")
        if not request_id:
            raise InvalidRequest("batch requires a request ID", action=action, field="request_id")
        return {"rows": [parse_fields(self.fields, action, row, index=i) for i, row in enumerate(rows)], "batch": True}


REQUIRED = Field(required=True)
ARGUMENT = Field(required=True, positional=True)
STRINGS = Field(repeat=True)
FILE = {"name": ARGUMENT, "path": ARGUMENT, "format": REQUIRED}
FLAG = Field("flag", default=False)
BRIEF = Field("flag", default=True, negative_name="detail")
TARGET = {"assignment": REQUIRED, "session_id": REQUIRED}
SELECTION = {
    "deliver": Field(repeat=True, description="selected version reference"),
    "delivery": Field(repeat=True, description="signed delivery request ID"),
}
STAGE = {
    "by": Field(choices=("user", "model"), description="use user for an explicitly requested architecture"),
    "require": Field(repeat=True, description="feature required in this and subsequent stages"),
    "stage_require": Field(repeat=True, description="feature required in this stage only"),
}


def normalize_selection(action, params):
    params["delivery"] = [key.strip() for key in params["delivery"]]
