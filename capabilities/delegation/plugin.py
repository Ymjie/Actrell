"""Standard work lifecycle and assignment actions."""

from . import view
from ...kernel.capabilities import Capability, OperationSpec
from ...kernel.schema import ActionSpec, Field, Access
from ...kernel.errors import InvalidRequest, PermissionDenied
from ...kernel.contracts import Route, Plan
from ...kernel.access import authorize
from ..assembly import lifecycle, status
from ..assembly.fields import (
    ARGUMENT, BRIEF, FILE, FLAG, REQUIRED, SELECTION, STAGE, STRINGS, TARGET, VERSIONS, normalize_selection,
)
from . import assignments, sessions, tasks
from .operations import close_assignment
from .context import context, check_capacity


def validate_combination(action, params):
    def invalid(key, reason):
        raise InvalidRequest(reason, action=action, field=key)

    if action == "context" and not 0 <= params["wait_bound"] <= 3600:
        invalid("wait_bound", "binding timeout must be between 0 and 3600 seconds")
    if action == "delegate":
        params["outputs"] = assignments.normalize_outputs(params["outputs"])
    if action == "resume" and params["live_session"] and params["no_live_sessions"]:
        invalid("live_session", "cannot combine live sessions and no live sessions")
    if action == "handoff":
        if params["reply_id"] and (params["message"] or params["turn_id"]):
            invalid("reply_id", "choose an existing reply or supply a new message")
        if params["turn_id"] and not params["message"]:
            invalid("turn_id", "a new turn requires a message")
        if not (params["summary"] or params["reply_id"] or params["message"]):
            invalid("summary", "provide a summary, reply ID or message")


def get_context(work, call):
    args = call.params
    result = work.response(**context(work, brief=args["brief"]))
    return tasks.changes(args["since"], result, brief=args["brief"])


def get_team(work, call):
    args = call.params
    return view.team(work, call.stage, detail=not args["brief"])


def receive(work, args):
    from . import replies

    return replies.receive(work, args)


def delegation_state(start):
    return {
        "host_features": sorted(start.host.supported), "recovery_actions": list(start.host.recovery_actions),
        "main_history": [start.host.identity()], "assignments": {}, "replies": {},
        "outcome": start.outcome, "constraints": start.constraints, "decisions": [],
    }


def assignment_target(work, action, params):
    if action == "receive":
        assignment = work.ext("delegation")["assignments"].get(params["assignment"])
        if assignment and assignment["status"] in ("returned", "withdrawn"):
            work.attach(work.data["stages"][assignment["stage"]])
            return True
        return False
    if action not in ("session", "withdraw", "bind", "handoff") or work.assignment:
        return False
    record = work.ext("delegation")["assignments"].get(params["assignment"])
    if not record:
        return False
    cleanup = bool(record.get("host_cleanup")) and action in ("session", "withdraw")
    if cleanup or record["status"] == "returned" and action in ("bind", "handoff"):
        work.attach(work.data["stages"][record["stage"]])
    return cleanup


def route(work, action, params):
    if action == "host:launch":
        if work.store.source != "host":
            raise PermissionDenied("host observation required")
        return Route(permission="bind", skip_policy=True)
    if action == "resume":
        return Route(skip_policy=work.data["status"] in ("complete", "cancelled"))
    cleanup = assignment_target(work, action, params)
    return Route(cleanup=cleanup, skip_policy=action == "receive" and cleanup)


def handoff_plan(work, params):
    if params["message"] is not None:
        authorize(work, "receive")
    return Plan(params)


def delegate_plan(work, params):
    return Plan({**params, "identity": work.model.identity(params["role"])})


DELEGATION = Capability(
    "delegation",
    project=view.project,
    queries={"related_assignments": view.related_assignments},
    actions={
        "activate": ActionSpec("create", None, {
            **STAGE, "outcome": REQUIRED, "architecture": Field(), "name": Field(), "reason": Field(),
            "workspace": Field(), "delivery_dir": Field(description="destination for accepted files"),
            "expect": Field(repeat=True, description="expected output name"), "constraint": STRINGS,
            "criterion": Field(repeat=True, description="condition to verify at acceptance"),
        }, description="create a persistent work item"),
        "transition": ActionSpec("write", lifecycle.transition, {
            **STAGE, "architecture": REQUIRED, "name": REQUIRED, "reason": REQUIRED, "carry": VERSIONS,
        }, description="seal this stage and start another architecture",
            required_options=("expected_revision", "request_id"), access=Access(primary=True), operations_first=True),
        "status": ActionSpec("read", status.status, {"brief": BRIEF, **SELECTION},
                             description="inspect progress and optional acceptance checks",
                             access=Access(public=True), history=True, validate=normalize_selection),
        "team": ActionSpec("read", get_team, {"brief": BRIEF},
                           description="inspect visible assignments and replies",
                           access=Access(public=True), history=True, bind_stage=True),
        "resume": ActionSpec("write", lifecycle.resume, {"live_session": STRINGS, "no_live_sessions": FLAG},
                             description="reconcile active sessions and pending work",
                             access=Access(primary=True, any_status=True), validate=validate_combination, route=route,
                             after_commit=status.resumed, replay=status.resumed),
        "bind": ActionSpec("write", sessions.update, {**TARGET, "thread_id": Field()},
                           description="associate an assignment with its actual session",
                           access=Access(feature="delegation"), route=route),
        "host:launch": ActionSpec("write", sessions.launch, {
            "assignment": REQUIRED, "parent_thread": REQUIRED, "call_id": REQUIRED, "name": Field(),
            "session_id": Field(), "thread_id": Field(),
        }, access=Access(internal=True), route=route),
        "withdraw": ActionSpec("write", sessions.update, {
            "assignment": REQUIRED, "reason": REQUIRED, "session_id": Field(),
        }, description="withdraw an assignment",
            access=Access(recovery=True), route=route),
        "receive": ActionSpec("write", receive, {
            **TARGET, "turn_id": REQUIRED, "message": Field(required=True, multiline=True),
        }, description="record a reply from a session",
            access=Access(use="replies", recovery=True), route=route),
        "handoff": ActionSpec("write", sessions.update, {
            **TARGET, "ref": VERSIONS, "summary": Field(), "reply_id": Field(use="replies"),
            "turn_id": Field(use="replies"), "message": Field(use="replies", multiline=True),
            "verdict": Field(default="partial", choices=("accepted", "partial", "blocked")),
        }, description="record a decision on a reply and its versions",
            access=Access(recovery=True), validate=validate_combination, route=route, plan=handoff_plan),
        "session": ActionSpec("proposal", sessions.update, {
            "assignment": REQUIRED, "action": ARGUMENT, "message": Field(), "timeout_ms": Field("int"),
        }, description="prepare a session control request",
            access=Access(feature="control", recovery=True), route=route),
        "block": ActionSpec("write", lifecycle.manage, {"reason": ARGUMENT},
                            description="pause work with a reason",
                            access=Access(primary=True), operations_first=True),
        "cancel": ActionSpec("write", lifecycle.manage, {"reason": ARGUMENT},
                             description="cancel work with a reason",
                             access=Access(primary=True, recovery=True), operations_first=True),
        "decide": ActionSpec("write", lifecycle.manage, {"reason": ARGUMENT},
                             description="record a decision",
                             access=Access(primary=True)),
        "context": ActionSpec("read", get_context, {
            "brief": FLAG, "wait_bound": Field("number", default=0, description="seconds to wait for binding"),
            "since": Field("object", description="previous member context"),
        }, description="show current duties and available actions",
            access=Access(public=True), validate=validate_combination),
        "delegate": ActionSpec("write", assignments.delegate, {
            "role": ARGUMENT, "responsibility": REQUIRED, "question": REQUIRED,
            "input": VERSIONS, "constraint": STRINGS, "exclude_session": STRINGS, "supersede": VERSIONS,
            "outputs": Field("object", repeat=True, item_name="output", properties=FILE,
                             use="provenance", requires=("output_dir",)),
            "task_key": Field(), "output_dir": Field(use="provenance"),
        }, description="prepare a role-based assignment",
            access=Access(feature="delegation", guard=check_capacity), validate=validate_combination, plan=delegate_plan),
    },
    initial=delegation_state,
    operations={"close-assignment": OperationSpec(close_assignment, Access(recovery=True))},
)
