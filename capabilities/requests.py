"""Build the installed action registry."""

from ..kernel.capabilities import Capability, Registry
from ..kernel.schema import ActionSpec, Field, Access
from ..kernel.errors import InvalidRequest
from . import lifecycle, sessions, tasks
from .access import context, check_capacity, check_native
from .manifest import validate_uses
from .delivery import DELIVERY
from .evidence.plugin import EVIDENCE
from .provenance.plugin import PROVENANCE
from .fields import REQUIRED, BRIEF, STRINGS, FILE, FLAG, STAGE, VERSIONS, SELECTION, TARGET, normalize_selection


def validate_combination(action, params):
    def invalid(key, reason):
        raise InvalidRequest(reason, action=action, field=key)

    if action == "context" and not 0 <= params["wait_bound"] <= 3600:
        invalid("wait_bound", "binding timeout must be between 0 and 3600 seconds")
    if action == "delegate":
        params["outputs"] = sessions.normalize_outputs(params["outputs"])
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


def receive(work, args):
    from . import replies

    return replies.receive(work, args)


def delegation_state(start):
    return {
        "host_features": sorted(start.host.supported), "recovery_actions": list(start.host.recovery_actions),
        "main_history": [start.host.identity()], "assignments": {}, "replies": {},
        "outcome": start.outcome, "constraints": start.constraints, "decisions": [],
    }


NATIVE_SYNC = Capability(
    "native_sync",
    actions={
        "native:bind": ActionSpec("write", lifecycle.native, {"id": REQUIRED}, access=Access(feature="native-sync", primary=True)),
        "native:complete": ActionSpec("proposal", lifecycle.native, {"id": REQUIRED}, access=Access(feature="native-sync", primary=True, any_status=True, guard=check_native)),
        "native:create": ActionSpec("proposal", lifecycle.native, {}, access=Access(feature="native-sync", primary=True, guard=check_native)),
        "native:get": ActionSpec("proposal", lifecycle.native, {}, access=Access(feature="native-sync", primary=True, any_status=True)),
    },
    initial=lambda start: {"native": None},
)

DELEGATION = Capability(
    "delegation",
    actions={
        "activate": ActionSpec("create", None, {
            **STAGE, "outcome": REQUIRED, "architecture": Field(), "name": Field(), "reason": Field(),
            "workspace": Field(), "delivery_dir": Field(), "expect": STRINGS, "constraint": STRINGS, "criterion": STRINGS,
        }),
        "transition": ActionSpec("write", lifecycle.transition, {
            **STAGE, "architecture": REQUIRED, "name": REQUIRED, "reason": REQUIRED, "carry": VERSIONS,
        }, required_options=("expected_revision", "request_id"), access=Access(primary=True)),
        "status": ActionSpec("read", lifecycle.status, {"brief": BRIEF, **SELECTION}, history=True, validate=normalize_selection),
        "team": ActionSpec("read", get_team, {"brief": BRIEF}, history=True),
        "resume": ActionSpec("write", lifecycle.resume, {"live_session": STRINGS, "no_live_sessions": FLAG}, access=Access(primary=True, any_status=True), validate=validate_combination),
        "bind": ActionSpec("write", sessions.update, {**TARGET, "thread_id": Field()}, access=Access(feature="delegation")),
        "host:launch": ActionSpec("write", sessions.launch, {
            "assignment": REQUIRED, "parent_thread": REQUIRED, "call_id": REQUIRED, "name": Field(),
            "session_id": Field(), "thread_id": Field(),
        }, access=Access(internal=True)),
        "withdraw": ActionSpec("write", sessions.update, {
            "assignment": REQUIRED, "reason": REQUIRED, "session_id": Field(),
        }, access=Access(recovery=True)),
        "receive": ActionSpec("write", receive, {**TARGET, "turn_id": REQUIRED, "message": REQUIRED}, access=Access(use="replies", recovery=True)),
        "handoff": ActionSpec("write", sessions.update, {
            **TARGET, "ref": VERSIONS, "summary": Field(), "reply_id": Field(use="replies"), "turn_id": Field(use="replies"), "message": Field(use="replies"),
            "verdict": Field(default="partial", choices=("accepted", "partial", "blocked")),
        }, access=Access(recovery=True), validate=validate_combination),
        "session": ActionSpec("proposal", sessions.update, {
            "assignment": REQUIRED, "action": REQUIRED, "message": Field(), "timeout_ms": Field("int"),
        }, access=Access(feature="control", recovery=True)),
        "block": ActionSpec("write", lifecycle.manage, {"reason": REQUIRED}, access=Access(primary=True)),
        "cancel": ActionSpec("write", lifecycle.manage, {"reason": REQUIRED}, access=Access(primary=True, recovery=True)),
        "decide": ActionSpec("write", lifecycle.manage, {"reason": REQUIRED}, access=Access(primary=True)),
        "context": ActionSpec("read", get_context, {
            "brief": FLAG, "wait_bound": Field("number", default=0), "since": Field("object"),
        }, validate=validate_combination),
        "delegate": ActionSpec("write", sessions.delegate, {
            "role": REQUIRED, "responsibility": REQUIRED, "question": REQUIRED,
            "input": VERSIONS, "constraint": STRINGS, "exclude_session": STRINGS, "supersede": VERSIONS,
            "outputs": Field("object", repeat=True, properties=FILE, use="provenance", requires=("output_dir",)),
            "task_key": Field(), "output_dir": Field(use="provenance"),
        }, access=Access(feature="delegation", guard=check_capacity), validate=validate_combination),
    },
    initial=delegation_state, grants={"close-assignment": Access(recovery=True)},
)

REGISTRY = Registry(DELEGATION, PROVENANCE, EVIDENCE, DELIVERY, NATIVE_SYNC)
PERMISSIONS = REGISTRY.permissions
ACTIONS = REGISTRY.actions
contract = REGISTRY.contract


def declared_uses(config, name):
    return validate_uses(config, name, REGISTRY)
