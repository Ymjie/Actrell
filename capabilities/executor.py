"""Entry and binding checks before evaluation."""

from ..kernel.errors import InvalidRequest, PermissionDenied, domain_errors
from ..kernel.contracts import ActionCall
from ..kernel.runtime import execute as dispatch
from . import activation
from .architectures import Request
from .delegation import sessions
from .requests import ACTIONS


def activate(host, request, load_model, *, capacity=None):
    if not isinstance(request, Request) or request.action != "activate":
        raise InvalidRequest("expected an activation request", field="action")
    spec = ACTIONS["activate"]
    with domain_errors("activate"):
        return activation.activate(host, spec.normalize(request, None), load_model, capacity=capacity)


def member_context(store, request, request_id, check, stage):
    spec = ACTIONS["context"]
    spec.validate_options("context", request_id, check, stage, store.revision)
    params = spec.normalize(request, request_id)
    data = sessions.wait_bound(store, params["wait_bound"])
    store.check_revision(data["revision"])
    return member_snapshot(store, data) or spec.handler(store.from_snapshot(data), ActionCall("context", params, "read"))


def member_snapshot(store, data):
    item = data["extensions"]["delegation"]["assignments"][store.actor]
    envelope = {"work_id": store.work_id, "revision": data["revision"]}
    if item["status"] == "prepared":
        return {**envelope, "pending": "bind"}
    if item["status"] in ("withdrawn", "returned"):
        return {
            **envelope, "status": item["status"], "stop": True, "actions": [], "stage": item["stage"],
            "reason": item.get("reason") or item["reply"]["verdict"],
            "closed_revision": item.get("closed_revision", item.get("returned_revision")),
            "host_cleanup": item.get("host_cleanup"),
        }
    return None


def execute(store, request, *, request_id=None, check=False, stage=None, instance=None):
    if stage and store.actor != "main":
        raise PermissionDenied("stage inspection requires the main session")
    if isinstance(request, Request) and request.action == "context" and store.actor != "main" and instance is None:
        with domain_errors(request.action):
            return member_context(store, request, request_id, check, stage)
    return dispatch(store, request, request_id=request_id, check=check, stage=stage, instance=instance)
