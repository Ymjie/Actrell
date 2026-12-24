"""Command arguments and session primitives for team workflows."""

from ..kernel.errors import InvalidRequest
from . import delegation, replies, sessions, team
from .commands import ARGUMENT, BRIEF, FILE, REQUIRED, STRINGS, TARGET, Command, Field
from .context import check_capacity


def validate_combination(action, params):
    def invalid(key, reason):
        raise InvalidRequest(reason, action=action, field=key)

    if action == "delegate":
        params["outputs"] = delegation.normalize_outputs(params["outputs"])
    if action == "handoff":
        if params["reply_id"] and (params["message"] or params["turn_id"]):
            invalid("reply_id", "choose an existing reply or supply a new message")
        if params["turn_id"] and not params["message"]:
            invalid("turn_id", "a new turn requires a message")
        if not (params["summary"] or params["reply_id"] or params["message"]):
            invalid("summary", "provide a summary, reply ID or message")


def get_team(work, call):
    return team.team(work, call.stage, detail=not call.params["brief"])


def delegate(handler, guard=check_capacity):
    return Command("write", handler, {
        "role": ARGUMENT, "responsibility": REQUIRED, "question": REQUIRED,
        "input": STRINGS, "constraint": STRINGS, "exclude_session": STRINGS, "supersede": STRINGS,
        "outputs": Field("object", repeat=True, item_name="output", properties=FILE, requires=("output_dir",)),
        "task_key": Field(), "output_dir": Field(),
    }, "prepare a role-based assignment", feature="delegation", guard=guard, validate=validate_combination)


def bind(handler):
    return Command("write", handler, {**TARGET, "thread_id": Field()},
                   "associate an assignment with its actual session", feature="delegation")


def handoff(handler):
    return Command("write", handler, {
        **TARGET, "ref": STRINGS, "summary": Field(), "reply_id": Field(),
        "turn_id": Field(), "message": Field(multiline=True),
        "verdict": Field(default="partial", choices=("accepted", "partial", "blocked")),
    }, "record a decision on a reply and its versions", recovery=True, validate=validate_combination)


def withdraw(handler):
    return Command("write", handler, {"assignment": REQUIRED, "reason": REQUIRED, "session_id": Field()},
                   "withdraw an assignment", recovery=True)


TEAM = Command("read", get_team, {"brief": BRIEF}, "inspect visible assignments and replies", public=True, history=True)
LAUNCH = Command("write", sessions.launch, {
    "assignment": REQUIRED, "parent_thread": REQUIRED, "call_id": REQUIRED, "name": Field(),
    "session_id": Field(), "thread_id": Field(),
}, internal=True, feature="delegation")
RECEIVE = Command("write", replies.receive, {
    **TARGET, "turn_id": REQUIRED, "message": Field(required=True, multiline=True),
}, "record a reply from a session", recovery=True)
SESSION = Command("proposal", sessions.control, {
    "assignment": REQUIRED, "action": ARGUMENT, "message": Field(), "timeout_ms": Field("int"),
}, "prepare a session control request", feature="control", recovery=True)
