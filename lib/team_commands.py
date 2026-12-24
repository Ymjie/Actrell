"""Command arguments and session primitives for team workflows."""

from . import delegation, replies, sessions, team
from .commands import ARGUMENT, BRIEF, FILE, REQUIRED, STRINGS, TARGET, Command, Field
from .context import check_capacity


def validate_outputs(action, params):
    params["outputs"] = delegation.normalize_outputs(params["outputs"])


def get_team(work, call):
    return team.team(work, call.stage, detail=not call.params["brief"])


def delegate(handler, guard=check_capacity):
    return Command("write", handler, {
        "role": ARGUMENT,
        "responsibility": Field(required=True, description="scope of the member's work"),
        "question": Field(required=True, description="concrete task or question to answer"),
        "input": Field(repeat=True, description="grant access to a specific version"),
        "constraint": STRINGS, "exclude_session": STRINGS,
        "supersede": Field(repeat=True, requires=("output_dir",), description="allow replacement of this version"),
        "outputs": Field("object", repeat=True, item_name="output", properties=FILE, requires=("output_dir",),
                         description="expected file with a path relative to the output directory"),
        "task_key": Field(description="logical task across attempts"),
        "output_dir": Field(description="dedicated output directory, omit for read-only work"),
    }, "prepare a role-based assignment", feature="delegation", guard=guard, validate=validate_outputs)


def assignments(work, *statuses, direct=False, leaf=False):
    items = work.data["assignments"]
    parents = set()
    if leaf:
        parents = {item["parent"] for item in items.values() if item["status"] in ("prepared", "bound")}
    for key, item in items.items():
        if item["instance_id"] != work.stage["instance_id"] or item["status"] not in statuses or key in parents:
            continue
        if (direct or work.assignment) and item["parent"] != work.actor.id:
            continue
        yield key, item


def bind_targets(work):
    return {key: "thread_id" if item.get("launch", {}).get("thread_id") else None
            for key, item in assignments(work, "prepared")}


def bind(handler):
    return Command("write", handler, {**TARGET, "thread_id": Field()},
                   "associate an assignment with its actual session", feature="delegation", targets=bind_targets)


def handoff_targets(work):
    received = replies.received_assignments(work)
    return {key: "reply_id" if key in received else "summary"
            for key, _ in assignments(work, "bound", direct=True, leaf=True)}


def handoff(handler):
    return Command("write", handler, {
        **TARGET, "ref": Field(repeat=True, description="version selected from this assignment"),
        "summary": Field(description="parent's assessment"),
        "reply_id": Field(excludes=("message", "turn_id"), description="select an existing reply"),
        "turn_id": Field(requires=("message",)),
        "message": Field(multiline=True, description="record a new verbatim reply"),
        "verdict": Field(default="partial", choices=("accepted", "partial", "blocked")),
    }, "record a decision on a reply and its versions", recovery=True,
       require_any=("summary", "reply_id", "message"), targets=handoff_targets)


def withdraw_targets(work):
    return {key: "session_id" if item["status"] == "bound" else None
            for key, item in assignments(work, "bound", "prepared", leaf=True)}


def withdraw(handler):
    return Command("write", handler, {"assignment": REQUIRED, "reason": REQUIRED, "session_id": Field()},
                   "withdraw an assignment", recovery=True, targets=withdraw_targets)


def receive_targets(work):
    return {key: None for key, _ in assignments(work, "bound", direct=True)}


def session_targets(work):
    return {key: None for key, _ in assignments(work, "bound")}


TEAM = Command("read", get_team, {"brief": BRIEF}, "inspect visible assignments and replies", public=True, history=True)
LAUNCH = Command("write", sessions.launch, {
    "assignment": REQUIRED, "parent_thread": REQUIRED, "call_id": REQUIRED, "name": Field(),
    "session_id": Field(), "thread_id": Field(),
}, internal=True, feature="delegation")
RECEIVE = Command("write", replies.receive, {
    **TARGET, "turn_id": REQUIRED, "message": Field(required=True, multiline=True),
}, "record a reply from a session", recovery=True, targets=receive_targets)
SESSION = Command("proposal", sessions.control, {
    "assignment": REQUIRED, "action": ARGUMENT, "message": Field(), "timeout_ms": Field("int"),
}, "prepare a session control request", feature="control", recovery=True, targets=session_targets)
