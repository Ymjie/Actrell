"""Action contracts shared by Python callers, CLI and task descriptions."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import math

from . import registration, sessions
from .access import context
from .errors import InvalidRequest
from .policy import plain


@dataclass(frozen=True, slots=True)
class Field:
    type: str = "str"
    required: bool = False
    repeat: bool = False
    default: object = None
    choices: tuple = ()

    def value(self, raw):
        if self.type == "str" and isinstance(raw, str) and raw.strip():
            if self.choices and raw not in self.choices:
                raise ValueError(f"expected one of {self.choices}")
            return raw
        if self.type == "flag" and type(raw) is bool:
            return raw
        if self.type == "number" and type(raw) in (float, int) and math.isfinite(raw):
            return raw
        if self.type == "object" and isinstance(raw, Mapping):
            return plain(raw)
        raise ValueError(f"expected {self.type}")

    def parse(self, raw):
        if self.repeat:
            if not isinstance(raw, (list, tuple)) or (self.required and not raw):
                raise ValueError("expected a nonempty list" if self.required else "expected a list")
            return [self.value(item) for item in raw]
        if raw is None and not self.required and self.default is None:
            return None
        return self.value(raw)


@dataclass(frozen=True, slots=True)
class ActionSpec:
    mode: str
    handler: Callable
    fields: Mapping[str, Field]
    batch: bool = False

    def row(self, action, params, index=None):
        if not isinstance(params, Mapping):
            raise InvalidRequest("expected an object", action=action, index=index)
        for key in params:
            if key not in self.fields:
                raise InvalidRequest("unknown field", action=action, field=key, index=index)
        result = {}
        for key, field in self.fields.items():
            if key not in params and field.required:
                raise InvalidRequest("required", action=action, field=key, index=index)
            raw = params.get(key, [] if field.repeat else field.default)
            try:
                result[key] = field.parse(raw)
            except ValueError as error:
                raise InvalidRequest(str(error), action=action, field=key, index=index) from error
        return result

    def normalize(self, request, request_id):
        action, params = request.action, request.params
        if not self.batch:
            return self.row(action, params)
        if not isinstance(params, Mapping) or "rows" not in params:
            return {"rows": [self.row(action, params)], "batch": False}
        rows = params["rows"]
        if len(params) != 1 or not isinstance(rows, (list, tuple)) or not rows:
            raise InvalidRequest("provide a nonempty list alone", action=action, field="rows")
        if not request_id:
            raise InvalidRequest("batch requires a request ID", action=action, field="request_id")
        return {"rows": [self.row(action, row, i) for i, row in enumerate(rows)], "batch": True}


def get_context(work, args):
    return work.response(**context(work, brief=args["brief"]))


REQUIRED = Field(required=True)
STRINGS = Field(repeat=True)
FILE = {"name": REQUIRED, "path": REQUIRED, "format": REQUIRED}
ACTIONS = {
    "context": ActionSpec("read", get_context, {
        "brief": Field("flag", default=False), "wait_bound": Field("number", default=0), "since": Field("object"),
    }),
    "delegate": ActionSpec("write", sessions.delegate, {
        "role": REQUIRED, "responsibility": REQUIRED, "question": REQUIRED,
        "input": STRINGS, "constraint": STRINGS, "exclude_session": STRINGS, "supersede": STRINGS,
        "outputs": Field("object", repeat=True), "task_key": Field(), "output_dir": Field(),
    }),
    "publish": ActionSpec("write", registration.register, {**FILE, "sources": STRINGS}, batch=True),
    "add-input": ActionSpec("write", registration.register, FILE, batch=True),
    "evidence": ActionSpec("write", registration.register, {
        "criterion": Field(), "basis": REQUIRED, "refs": STRINGS, "receipt": Field(),
    }, batch=True),
}
