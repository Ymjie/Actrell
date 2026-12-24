"""The parent delegates implementation, binds sessions and accepts explicit handoffs."""

from ...lib import delegation, sessions, standard, team_commands
from ...lib.commands import REQUIRED, Command
from .._shared import review as rules
from .._shared.coordination import team_context
from . import review


def initial_state(settings):
    return {"baselines": {}, "grants": [], "reviews": {}, "criterion_reviews": {}}


def context(work, *, brief=False):
    guide = rules.instructions(work)
    return team_context(work, guide, (
        "用 delegate member --responsibility '职责' --question '具体实施任务' 分派实施，按授权启动真实成员会话。"
        "文件交付需指定 --output-dir 和 --output，由实施成员发布，主会话核对并采纳。"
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
    return sessions.handoff(work, call, item)


commands = {
    "context": standard.CONTEXT,
    "status": standard.STATUS,
    "add-input": standard.ADD_INPUT,
    "artifacts": standard.ARTIFACTS,
    "team": team_commands.TEAM,
    "delegate": team_commands.delegate(delegate),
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
    "withdraw": team_commands.withdraw(sessions.withdraw),
    "evidence": standard.EVIDENCE,
    "deliver": standard.DELIVER,
    "finish": standard.FINISH,
    "transition": standard.TRANSITION,
    "decide": standard.DECIDE,
    "block": standard.BLOCK,
    "cancel": standard.CANCEL,
    "resume": standard.RESUME,
    "native:get": standard.NATIVE_GET,
    "native:create": standard.NATIVE_CREATE,
    "native:bind": standard.NATIVE_BIND,
    "native:complete": standard.NATIVE_COMPLETE,
}

permissions = {
    "main": ("add-input", "delegate", "bind", "receive", "grant-input", "receipts", "handoff", "withdraw",
             "session", "evidence", "deliver", "finish", "transition", "decide", "block", "cancel", "resume",
             "native:get", "native:create", "native:bind", "native:complete"),
    "member": ("publish",),
    "reviewer": ("baseline", "review"),
}
