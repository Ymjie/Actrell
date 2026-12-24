"""Action contracts shared by Python callers, CLI and task descriptions."""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from . import delivery, lifecycle, registration, replies, sessions, tasks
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
    history: bool = False
    required_options: tuple = ()

    @property
    def options(self):
        options = [] if self.mode == "create" else ["expected_revision"]
        if self.mode == "write":
            options.extend(("check", "request_id"))
        if self.history:
            options.append("stage")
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
        fields = {}
        for key, field in self.fields.items():
            item = {"type": field.type, "required": field.required, "repeat": field.repeat}
            if not field.required:
                item["default"] = [] if field.repeat else field.default
            if field.choices:
                item["choices"] = list(field.choices)
            fields[key] = item
        result = {"mode": self.mode, "params": fields, "options": self.options,
                  "required_options": list(self.required_options)}
        if self.batch:
            result["batch"] = {"field": "rows", "min_items": 1, "required_options": ["request_id"]}
        return result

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
            values = self.row(action, params)
            validate_combination(action, values)
            return values
        if not isinstance(params, Mapping) or "rows" not in params:
            return {"rows": [self.row(action, params)], "batch": False}
        rows = params["rows"]
        if len(params) != 1 or not isinstance(rows, (list, tuple)) or not rows:
            raise InvalidRequest("provide a nonempty list alone", action=action, field="rows")
        if not request_id:
            raise InvalidRequest("batch requires a request ID", action=action, field="request_id")
        return {"rows": [self.row(action, row, i) for i, row in enumerate(rows)], "batch": True}


def validate_combination(action, params):
    def invalid(key, reason):
        raise InvalidRequest(reason, action=action, field=key)

    if action == "context" and not 0 <= params["wait_bound"] <= 3600:
        invalid("wait_bound", "binding timeout must be between 0 and 3600 seconds")
    if action == "delegate" and params["outputs"] and not params["output_dir"]:
        invalid("output_dir", "outputs require a directory")
    if action == "resume" and params["live_session"] and params["no_live_sessions"]:
        invalid("live_session", "cannot combine live sessions and no live sessions")
    if action == "handoff":
        if params["reply_id"] and (params["message"] or params["turn_id"]):
            invalid("reply_id", "choose an existing reply or supply a new message")
        if params["turn_id"] and not params["message"]:
            invalid("turn_id", "a new turn requires a message")
        if not (params["summary"] or params["reply_id"] or params["message"]):
            invalid("summary", "provide a summary, reply ID or message")


def get_context(work, args):
    result = work.response(**context(work, brief=args["brief"]))
    return tasks.changes(args["since"], result, brief=args["brief"])


def get_team(work, args):
    return sessions.team(work, args["stage"], detail=not args["brief"])


def get_artifacts(work, args):
    return work.artifacts.view(args["ref"], brief=args["brief"])


def coordinate(work, args):
    return work.response(stage=work.stage["id"], coord=args["result"])


REQUIRED = Field(required=True)
STRINGS = Field(repeat=True)
FILE = {"name": REQUIRED, "path": REQUIRED, "format": REQUIRED}
FLAG = Field("flag", default=False)
BRIEF = Field("flag", default=True)
TARGET = {"assignment": REQUIRED, "session_id": REQUIRED}
SELECTION = {"deliver": STRINGS, "delivery": STRINGS}
STAGE = {"by": Field(choices=("user", "model")), "require": STRINGS, "stage_require": STRINGS}
ACTIONS = {
    "activate": ActionSpec("create", lifecycle.activate, {
        **STAGE, "outcome": REQUIRED, "architecture": Field(), "name": Field(), "reason": Field(),
        "workspace": Field(), "delivery_dir": Field(), "expect": STRINGS, "constraint": STRINGS, "criterion": STRINGS,
    }),
    "transition": ActionSpec("write", lifecycle.transition, {
        **STAGE, "architecture": REQUIRED, "name": REQUIRED, "reason": REQUIRED, "carry": STRINGS,
    }, required_options=("expected_revision", "request_id")),
    "status": ActionSpec("read", lifecycle.status, {"brief": BRIEF, **SELECTION}, history=True),
    "team": ActionSpec("read", get_team, {"brief": BRIEF}, history=True),
    "artifacts": ActionSpec("read", get_artifacts, {"brief": BRIEF, "ref": STRINGS}),
    "resume": ActionSpec("write", lifecycle.resume, {"live_session": STRINGS, "no_live_sessions": FLAG}),
    "finish": ActionSpec("write", lifecycle.finish, SELECTION),
    "deliver": ActionSpec("write", delivery.reserve, {
        "ref": Field(required=True, repeat=True), "batch_dir": Field(),
    }, required_options=("request_id",)),
    "bind": ActionSpec("write", sessions.update, {**TARGET, "thread_id": Field()}),
    "host:launch": ActionSpec("write", sessions.launch, {
        "assignment": REQUIRED, "parent_thread": REQUIRED, "call_id": REQUIRED, "name": Field(),
        "session_id": Field(), "thread_id": Field(),
    }),
    "withdraw": ActionSpec("write", sessions.update, {
        "assignment": REQUIRED, "reason": REQUIRED, "session_id": Field(),
    }),
    "receive": ActionSpec("write", replies.receive, {**TARGET, "turn_id": REQUIRED, "message": REQUIRED}),
    "handoff": ActionSpec("write", sessions.update, {
        **TARGET, "ref": STRINGS, "summary": Field(), "reply_id": Field(), "turn_id": Field(), "message": Field(),
        "verdict": Field(default="partial", choices=("accepted", "partial", "blocked")),
    }),
    "session": ActionSpec("proposal", sessions.update, {
        "assignment": REQUIRED, "action": REQUIRED, "message": Field(), "timeout_ms": Field("int"),
    }),
    "block": ActionSpec("write", lifecycle.manage, {"reason": REQUIRED}),
    "cancel": ActionSpec("write", lifecycle.manage, {"reason": REQUIRED}),
    "decide": ActionSpec("write", lifecycle.manage, {"reason": REQUIRED}),
    "native:bind": ActionSpec("write", lifecycle.native, {"id": REQUIRED}),
    "native:complete": ActionSpec("proposal", lifecycle.native, {"id": REQUIRED}),
    "native:get": ActionSpec("proposal", lifecycle.native, {}),
    "native:create": ActionSpec("proposal", lifecycle.native, {}),
    "context": ActionSpec("read", get_context, {
        "brief": FLAG, "wait_bound": Field("number", default=0), "since": Field("object"),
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

PERMISSIONS = {key for key, spec in ACTIONS.items() if spec.mode in ("write", "proposal") and not key.startswith("host:")}
PERMISSIONS.update(("grant-inputs", "close-assignment", "use-child-outputs"))


def contract(model, action):
    if action in ACTIONS and action != "activate":
        return ACTIONS[action]
    declaration = model.actions.get(action[6:]) if action.startswith("coord:") else None
    if not declaration:
        raise InvalidRequest(f"unknown action: {action}", action=action, field="action")
    fields = {}
    for name, options in declaration.get("params", {}).items():
        default = False if options.get("type") == "flag" else None
        fields[name] = Field(**options, default=default)
    mode = declaration["mode"]
    return ActionSpec(mode, coordinate, fields, history=mode == "read")
