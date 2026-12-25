"""Prepare, bind and accept the work of direct participants."""

from ...kernel import Field, PermissionDenied, action
from .api import ARGUMENT, BRIEF, FILE, REQUIRED
from .lib import delegation, evidence, replies, rules, sessions, targets, team
from .lib.context import check_capacity, context as task_context

PARENTS = ("main",)
TARGET = {"assignment": REQUIRED, "session_id": REQUIRED}


def initial_state(settings, args):
    return {"baselines": {}, "grants": [], "reviews": {}, "criterion_reviews": {}}


def context(work, *, brief=False):
    guide = rules.instructions(work)
    return task_context(work, guide, brief=brief)


def validate_outputs(action, params):
    params["outputs"] = delegation.normalize_outputs(params["outputs"])


def invitation(work, call, result):
    key = work.store.entry_key(result["assignment"]["assignment_id"])
    return {**result, "member_key": key}


@action(group="协作", mode="read", name="team", public=True, fields={"brief": BRIEF})
def inspect_team(work, brief: bool = True):
    """查看成员进度，--detail 包含原始回复。"""
    return team.team(work, detail=not brief)


@action(group="协作", roles=PARENTS, feature="delegation", guard=check_capacity,
        validate=validate_outputs, after_commit=invitation, on_replay=invitation,
        params={
            "role": ARGUMENT,
            "responsibility": Field(required=True, description="scope of the member's work"),
            "question": Field(required=True, description="concrete task or question to answer"),
            "input": Field(repeat=True, description="grant access to a specific version"),
            "constraint": Field(repeat=True), "exclude_session": Field(repeat=True),
            "supersede": Field(repeat=True, requires=("output_dir",), description="allow replacing this version"),
            "outputs": Field("object", repeat=True, item_name="output", properties=FILE, requires=("output_dir",),
                             description="expected file with a path relative to the output directory"),
            "task_key": Field(description="logical task across attempts"),
            "output_dir": Field(description="dedicated output directory, omit for read-only work"),
        })
def delegate(work, call):
    """登记成员职责和问题，生成专用入口。
    Example: delegate member --responsibility 核对 --question 哪些编号重复
    """
    if delegation.role_identity(work, call.params["role"]) == "reviewer":
        rules.check_reviewer(work, call.params)
    return delegation.delegate(work, call)


@action(group="宿主", name="host:launch", internal=True, roles=PARENTS, feature="delegation",
        params={"assignment": REQUIRED, "parent_thread": REQUIRED, "call_id": REQUIRED,
                "name": Field(), "session_id": Field(), "thread_id": Field()})
def launch(work, call):
    """记录宿主观察到的创建调用。"""
    return sessions.launch(work, call)


@action(group="协作", roles=PARENTS, host=True, feature="delegation", targets=targets.bind_targets,
        params={**TARGET, "thread_id": Field()})
def bind(work, call):
    """绑定真实会话，复核者须独立于实施者。"""
    item = sessions.target(work, call.params)
    if item["identity"] == "reviewer":
        rules.check_independence(work, item, call)
    return sessions.bind(work, call, item)


@action(group="协作", mode="proposal", roles=PARENTS, feature="control", recovery=True,
        targets=targets.session_targets,
        params={"assignment": REQUIRED, "action": ARGUMENT, "message": Field(), "timeout_ms": Field("int")})
def session(work, call):
    """请求宿主操作已绑定的成员会话。"""
    return sessions.control(work, call)


@action(group="协作", roles=PARENTS, host=True, recovery=True, targets=targets.receive_targets,
        params={**TARGET, "turn_id": REQUIRED, "message": Field(required=True, multiline=True)})
def receive(work, call):
    """保存成员在指定轮次的原话。"""
    return replies.receive(work, call)


@action(group="协作", roles=PARENTS, recovery=True, targets=targets.handoff_targets,
        require_any=("summary", "reply_id", "message"), params={
            **TARGET, "ref": Field(repeat=True, description="version selected from this assignment"),
            "summary": Field(description="parent's assessment"),
            "reply_id": Field(excludes=("message", "turn_id"), description="select an existing reply"),
            "turn_id": Field(requires=("message",)),
            "message": Field(multiline=True, description="record a new verbatim reply"),
            "verdict": Field(default="partial", choices=("accepted", "partial", "blocked")),
            "basis": Field(description="support an acceptance criterion with this handoff"),
            "criterion": Field(requires=("basis",)),
        })
def handoff(work, call):
    """核对回复并选择采纳的成果。主会话可同时登记验收依据。"""
    args = call.params
    key = args["assignment"]
    item = sessions.target(work, args)
    if item["identity"] == "reviewer":
        rules.check_handoff(work, key, args["verdict"])
    if args["basis"] and (not work.actor.primary or args["verdict"] != "accepted"):
        raise PermissionDenied("basis requires an accepted main-session handoff")
    result = sessions.handoff(work, call, item)
    if args["basis"]:
        if result["reused"]:
            raise ValueError("use evidence for an already closed handoff")
        result["evidence"] = evidence.support(work, args["basis"], args["criterion"], args["ref"], key)
    return result


@action(group="协作", roles=PARENTS, recovery=True, targets=targets.withdraw_targets,
        params={"assignment": REQUIRED, "reason": REQUIRED, "session_id": Field()})
def withdraw(work, call):
    """撤回委派。"""
    return sessions.withdraw(work, call)
