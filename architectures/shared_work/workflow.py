"""Shared implementation, optional nested delegation, board and append-only facts."""

from ...kernel import PermissionDenied
from ...lib import delegation, lifecycle, sessions, standard, team_commands
from ...lib.commands import FLAG, REQUIRED, STRINGS, Command, Field
from ...lib.context import check_capacity
from .._shared import review as rules
from .._shared.coordination import team_context
from . import board, factgraph, review


def initial_state(settings):
    maximum = settings.get("max_members")
    if maximum is not None and (type(maximum) is not int or maximum < 1):
        raise ValueError("max_members must be a positive integer")
    if type(settings.get("member_delegation", False)) is not bool:
        raise ValueError("member_delegation must be a boolean")
    return {
        "baselines": {}, "grants": [], "reviews": {}, "criterion_reviews": {},
        "board": {"items": {}, "events": []}, "facts": [],
    }


def limits(work):
    maximum = work.stage["settings"].get("max_members")
    remaining = None
    if maximum is not None:
        active = sum(item["status"] in ("prepared", "bound") for item in work.data["assignments"].values())
        remaining = max(0, maximum - active)
    return {"max_members": maximum, "project_slots": remaining}


def delegation_issue(work, capacity):
    if work.actor.identity == "member" and not work.stage["settings"].get("member_delegation"):
        return "request assistance with offer or message"
    if capacity["project_slots"] == 0:
        return "team at max_members capacity"
    return None


def can_delegate(work, action):
    check_capacity(work, action)
    if issue := delegation_issue(work, limits(work)):
        raise PermissionDenied(issue)


def context(work, *, brief=False):
    guide = rules.instructions(work)
    if work.actor.identity != "reviewer":
        guide["limits"] = limits(work)
        if issue := delegation_issue(work, guide["limits"]):
            guide["wait"] = issue
    return team_context(work, guide, (
        "先用 delegate member --responsibility '职责' --question '具体子任务' 委派一项可核验的工作，"
        "按授权启动真实成员会话。主会话可并行实施。验收需要至少一份有效的实施成员交接。"
    ), brief=brief)


def delegate(work, call):
    if delegation.role_identity(work, call.params["role"]) == "reviewer":
        rules.check_reviewer(work, call.params)
    return delegation.delegate(work, call)


def bind(work, call):
    item = sessions.target(work, call.params)
    if item["identity"] == "reviewer":
        rules.check_independence(work, item, call)
    return sessions.bind(work, call, item)


def handoff(work, call):
    key = call.params["assignment"]
    item = sessions.target(work, call.params)
    if item["identity"] == "reviewer":
        rules.check_handoff(work, key, call.params["verdict"])
    result = sessions.handoff(work, call, item)
    if not result["reused"]:
        board.release_claims(work, key)
    return result


def withdraw(work, call):
    result = sessions.withdraw(work, call)
    board.release_claims(work, call.params["assignment"])
    return result


def cancel(work, call):
    result = lifecycle.manage(work, call)
    if result["status"] == "cancelled":
        board.release_claims(work)
    return result


commands = {
    "context": standard.CONTEXT,
    "status": standard.STATUS,
    "add-input": standard.ADD_INPUT,
    "artifacts": standard.ARTIFACTS,
    "team": team_commands.TEAM,
    "delegate": team_commands.delegate(delegate, can_delegate),
    "host:launch": team_commands.LAUNCH,
    "bind": team_commands.bind(bind),
    "session": team_commands.SESSION,
    "publish": standard.PUBLISH,
    "receive": team_commands.RECEIVE,
    "baseline": Command("write", review.baseline, {"basis": REQUIRED}),
    "grant-input": Command("write", review.grant_input, rules.GRANT_FIELDS, feature="delegation"),
    "review": Command("write", review.submit, rules.REVIEW_FIELDS),
    "receipts": Command("read", rules.receipts, rules.RECEIPT_FIELDS, history=True),
    "handoff": team_commands.handoff(handoff),
    "withdraw": team_commands.withdraw(withdraw),
    "board": Command("read", board.run, {"since": Field("int")}, history=True),
    "offer": Command("write", board.run, {"text": REQUIRED}),
    "note": Command("write", board.run, {"text": REQUIRED}),
    "challenge": Command("write", board.run, {"text": REQUIRED}),
    "message": Command("write", board.run, {"to": REQUIRED, "text": REQUIRED}),
    "claim": Command("write", board.run, {"item": REQUIRED}),
    "release": Command("write", board.run, {"item": REQUIRED, "text": REQUIRED}),
    "done": Command("write", board.run, {"item": REQUIRED, "text": REQUIRED}),
    "resolve": Command("write", board.run, {"item": REQUIRED, "text": REQUIRED}),
    "facts": Command("read", factgraph.read, {
        "id": Field(), "history": FLAG, "tag": STRINGS, "query": Field(), "type": Field(),
        "status": Field(), "source_agent": Field(), "limit": Field("int"),
    }, history=True, guard=factgraph.require_access),
    "questions": Command("read", factgraph.read, {}, history=True, guard=factgraph.require_access),
    "add-fact": Command("write", factgraph.write, {"data": Field("json", required=True)}, guard=factgraph.require_access),
    "update-fact": Command("write", factgraph.write, {"data": Field("json", required=True)}, guard=factgraph.require_access),
    "evidence": standard.EVIDENCE,
    "deliver": standard.DELIVER,
    "finish": standard.FINISH,
    "transition": standard.TRANSITION,
    "decide": standard.DECIDE,
    "block": standard.BLOCK,
    "cancel": Command("write", cancel, standard.CANCEL.fields, recovery=True),
    "resume": standard.RESUME,
    "native:get": standard.NATIVE_GET,
    "native:create": standard.NATIVE_CREATE,
    "native:bind": standard.NATIVE_BIND,
    "native:complete": standard.NATIVE_COMPLETE,
}

collaboration = ("board", "offer", "note", "challenge", "message", "claim", "release", "done",
                 "facts", "questions", "add-fact", "update-fact")
permissions = {
    "main": ("add-input", "publish", "delegate", "bind", "receive", "grant-input", "receipts", "handoff",
             "withdraw", "session", *collaboration, "resolve", "evidence", "deliver", "finish", "transition",
             "decide", "block", "cancel", "resume", "native:get", "native:create", "native:bind", "native:complete"),
    "member": ("publish", "delegate", "bind", "session", "withdraw", "receive", "handoff", *collaboration),
    "reviewer": ("baseline", "review"),
}
