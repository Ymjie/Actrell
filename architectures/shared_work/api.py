"""File registration, acceptance, lifecycle and native objective interfaces."""

from ...kernel import Field, InvalidRequest, InvalidState, PermissionDenied, action
from ...kernel.interfaces import overview
from ...kernel.projection import changes
from .lib import acceptance, board, delivery, evidence, facts, lifecycle, provenance, status

REQUIRED = Field(required=True)
ARGUMENT = Field(required=True, positional=True)
FILE = {"name": ARGUMENT, "path": ARGUMENT, "format": REQUIRED}
BRIEF = Field("flag", default=True, negative_name="detail")
SELECTION = {
    "deliver": Field(repeat=True, description="selected version reference"),
    "delivery": Field(repeat=True, description="signed delivery request ID"),
}


def normalize_selection(action, params):
    params["delivery"] = [key.strip() for key in params["delivery"]]


def check_publish(work, action):
    if work.assignment and not work.assignment["output_dir"]:
        raise PermissionDenied("read-only assignment")


def validate_wait(action, params):
    if not 0 <= params["wait_bound"] <= 3600:
        raise InvalidRequest("binding timeout must be between 0 and 3600 seconds", action=action, field="wait_bound")


@action(group="工作项", mode="read", public=True, host=True, validate=validate_wait)
def context(work, brief: bool = False, wait_bound: float = 0, since: dict | None = None):
    """查看当前职责、约束和接口分组。成员可等待绑定或对比上一次上下文。"""
    task = overview(work, brief=brief)
    if work.actor.primary and work.store.source == "host":
        task.update(facts.progress(work))
    return changes(since, work.response(**task), brief=brief)


@action(group="工作项", name="status", mode="read", public=True, host=True,
        params={"brief": BRIEF, **SELECTION}, validate=normalize_selection)
def inspect_status(work, call):
    """查看进度和验收缺口。用 --detail 查看完整记录。"""
    return status.status(work, call)


@action(group="文件", mode="read", public=True, fields={"brief": BRIEF})
def artifacts(work, brief: bool = True, ref: list[str] = ()):
    """查看可读文件版本及其来源。"""
    return work.artifacts.view(ref, brief=brief)


@action(group="文件", feature="local-files", params=FILE, normalize_row=provenance.normalize,
        on_replay=provenance.replay)
def add_input(work, call):
    """登记原始文件。
    Example: add-input orders orders.csv --format csv
    """
    return provenance.register(work, call)


@action(group="文件", feature="local-files", roles=("main", "member"), guard=check_publish,
        params={**FILE, "sources": Field(repeat=True, item_name="source")},
        normalize_row=provenance.normalize, on_replay=provenance.replay)
def publish(work, call):
    """发布新版本并关联实际来源。
    Example: publish report result.csv --format csv --source orders@1
    """
    return provenance.register(work, call)


@action(group="验收", name="evidence", normalize_row=evidence.normalize, on_replay=evidence.replay,
        params={"criterion": ARGUMENT, "basis": REQUIRED, "refs": Field(repeat=True, item_name="ref"),
                "receipt": Field()})
def register_evidence(work, call):
    """登记验收条件及核对依据。"""
    return evidence.register(work, call)


def signed(work, call, result):
    return delivery.recover(work.store, call.request_id)


def verify_signature(work, call, result):
    return delivery.replay(work, call.request_id)


@action(group="验收", feature="local-files", required_options=("request_id",), guard=delivery.check_delivery,
        before_commit=delivery.staging, after_commit=signed, on_replay=verify_signature,
        params={"ref": Field(required=True, repeat=True, description="REF or REF=RELATIVE_PATH"),
                "batch_dir": Field(description="child directory for this batch")})
def deliver(work, call):
    """将验收通过的版本复制到新目录并签收。"""
    return delivery.reserve(work, call)


@action(group="验收", fields={**SELECTION, "criterion": {"requires": ("basis",)}}, validate=normalize_selection)
def finish(work, deliver: list[str] = (), delivery: list[str] = (),
           basis: str | None = None, criterion: str | None = None):
    """验收所选成果并完成工作，可同时补充核对依据。
    Example: finish --basis '已逐行核对'
    """
    selection = acceptance.final_selection(work, deliver, delivery)
    evidence.support(work, basis, criterion, list(selection.deliver))
    return acceptance.finish(work, selection)


@action(group="工作项", any_status=True, resuming=True, after_commit=status.resumed, on_replay=status.resumed,
        params={"live_session": Field(repeat=True, excludes=("no_live_sessions",)),
                "no_live_sessions": Field("flag", default=False)})
def resume(work, call):
    """恢复工作并核对待处理记录。"""
    return lifecycle.resume(work, call)


@action(group="工作项", fields={"reason": ARGUMENT})
def decide(work, reason: str):
    """记录决策和原因。"""
    return lifecycle.record(work, "decide", reason)


@action(group="工作项", fields={"reason": ARGUMENT})
def block(work, reason: str):
    """暂停工作并记录原因。"""
    work.data["status"] = "blocked"
    return lifecycle.record(work, "block", reason)


@action(group="工作项", recovery=True, fields={"reason": ARGUMENT})
def cancel(work, reason: str):
    """取消工作并记录原因。"""
    progress = facts.progress(work)
    pending = progress["pending_assignments"] or progress["pending_deliveries"]
    work.data["status"] = "cancelling" if pending else "cancelled"
    if not pending:
        board.release_claims(work)
    return lifecycle.record(work, "cancel", reason)


def check_native(work, action):
    bound = work.state["native"]
    if action == "native:complete" and (work.data["status"] != "complete" or not bound):
        raise PermissionDenied("finish the work item and verify its native ID before syncing")
    if action == "native:create" and bound:
        raise InvalidState("native ID already bound")


@action(group="宿主", name="native:get", mode="proposal", feature="native-sync", any_status=True)
def native_get(work):
    """请求查看宿主目标。"""
    return work.response(operation={"action": "get", "objective": work.data["outcome"]})


@action(group="宿主", name="native:create", mode="proposal", feature="native-sync", guard=check_native)
def native_create(work):
    """请求创建宿主目标。"""
    return work.response(operation={"action": "create", "objective": work.data["outcome"]})


@action(group="宿主", name="native:bind", feature="native-sync")
def native_bind(work, id: str):
    """绑定宿主目标 ID。"""
    native_id = id.strip()
    if work.state["native"] and work.state["native"] != native_id:
        raise InvalidState("native ID already bound")
    if not work.state["native"]:
        work.state["native"] = native_id
        work.changed("native-bound")
    return work.response(native=native_id)


@action(group="宿主", name="native:complete", mode="proposal", feature="native-sync", any_status=True,
        guard=check_native)
def native_complete(work, id: str):
    """请求完成已绑定的宿主目标。"""
    if id != work.state["native"]:
        raise InvalidState("native ID does not match the bound objective")
    return work.response(operation={"action": "complete", "objective": work.data["outcome"]})
