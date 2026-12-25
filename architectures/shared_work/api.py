"""File registration, acceptance, lifecycle and native objective interfaces."""

from ...kernel import Field, action
from ...kernel.interfaces import overview
from .lib import acceptance, delivery, evidence, lifecycle, native_sync, provenance, status
from ...kernel import InvalidRequest, PermissionDenied
from ...kernel.projection import changes
from .lib import board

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
    task = overview(work, work.model.context(work, brief=brief))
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


@action(group="验收", params={**SELECTION, "basis": Field(), "criterion": Field(requires=("basis",))},
        validate=normalize_selection)
def finish(work, call):
    """验收所选成果并完成工作，可同时补充核对依据。
    Example: finish --basis '已逐行核对'
    """
    args = call.params
    selection = acceptance.final_selection(work, args["deliver"], args["delivery"])
    evidence.support(work, args["basis"], args["criterion"], list(selection.deliver))
    return acceptance.finish(work, selection)


@action(group="工作项", any_status=True, resuming=True, after_commit=status.resumed, on_replay=status.resumed,
        params={"live_session": Field(repeat=True, excludes=("no_live_sessions",)),
                "no_live_sessions": Field("flag", default=False)})
def resume(work, call):
    """恢复工作并核对待处理记录。"""
    return lifecycle.resume(work, call)


@action(group="工作项", params={"reason": ARGUMENT})
def decide(work, call):
    """记录决策和原因。"""
    return lifecycle.manage(work, call)


@action(group="工作项", params={"reason": ARGUMENT})
def block(work, call):
    """暂停工作并记录原因。"""
    return lifecycle.manage(work, call)


@action(group="工作项", recovery=True, params={"reason": ARGUMENT})
def cancel(work, call):
    """取消工作并记录原因。"""
    result = lifecycle.manage(work, call)
    if result["status"] == "cancelled":
        board.release_claims(work)
    return result


@action(group="宿主", name="native:get", mode="proposal", feature="native-sync", any_status=True, params={})
def native_get(work, call):
    """请求查看宿主目标。"""
    return native_sync.native(work, call)


@action(group="宿主", name="native:create", mode="proposal", feature="native-sync",
        guard=native_sync.check_native, params={})
def native_create(work, call):
    """请求创建宿主目标。"""
    return native_sync.native(work, call)


@action(group="宿主", name="native:bind", feature="native-sync", params={"id": REQUIRED})
def native_bind(work, call):
    """绑定宿主目标 ID。"""
    return native_sync.native(work, call)


@action(group="宿主", name="native:complete", mode="proposal", feature="native-sync", any_status=True,
        guard=native_sync.check_native, params={"id": REQUIRED})
def native_complete(work, call):
    """请求完成已绑定的宿主目标。"""
    return native_sync.native(work, call)
