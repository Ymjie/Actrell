"""Execute one normalized request on a fresh draft, retrying optimistic conflicts."""

import time
from collections.abc import Mapping
from copy import deepcopy
from functools import partial

from ..kernel.errors import (
    InvalidRequest,
    InvalidState,
    PermissionDenied,
    domain_errors,
)
from ..kernel.idempotency import remember, replay
from ..kernel.store import ConcurrentChange
from ..kernel.values import nonempty
from . import delivery, facts, provenance, status
from .access import authorize, command
from .batch import normalize_rows
from .commands import Call, Request
from .coordination import member_snapshot, wait_bound
from .standard import CONTEXT


def target_stage(data, stage=None, action=None, assignment=None):
    if stage:
        if stage not in data["stages"]:
            raise InvalidState(f"unknown stage {stage!r}", stage=stage)
        return data["stages"][stage]
    # A late turn or a repeated binding belongs to the original team, even after a transition.
    if action in ("receive", "bind", "handoff") and isinstance(assignment, str):
        record = data["assignments"].get(assignment)
        if record and record["status"] in ("returned", "withdrawn"):
            return data["stages"][record["stage"]]
    return data["stages"][data["current_stage"]]


def reused(work, call, saved):
    result = dict(saved["result"])
    if call.action == "deliver":
        result = delivery.replay(work, call.request_id)
    elif call.action == "resume":
        result = status.resumed(work, call, result)
    elif call.action in ("publish", "add-input"):
        result = provenance.replay(work, call.action, result, call.request_id)
    elif call.action == "evidence":
        items = result.get("results") or [result["evidence"]]
        result["valid"] = all(not facts.evidence_issue(work, item) for item in items)
    result.update(reused=True, committed_revision=saved["revision"], committed_stage=saved["stage"])
    return work.response(**result)


def preview(work):
    for change in work.changes:
        if work.assignment and change["event"] == "publish":
            change["sources"] = [ref for ref in change["sources"] if work.artifacts.visible(work.artifacts.items[ref])]
    return work.changes


def evaluate(work, request, request_id, check, stage):
    action = request.action
    spec = command(work.model, action)
    spec.validate_options(action, request_id, check, stage, work.store.revision)
    params = spec.normalize(request, request_id)
    if spec.normalize_row:
        params["rows"] = normalize_rows(work, action, params["rows"], spec.normalize_row)
    call = Call(action, params, request_id, stage)
    if saved := replay(work, None if check else request_id, action, params):
        return reused(work, call, saved)
    item = work.data["assignments"].get(params.get("assignment"))
    late = action == "receive" and item and item["status"] in ("returned", "withdrawn")
    authorize(work, action, late_reply=late)
    original = work.response()
    result = spec.handler(work, call)
    if spec.mode != "write":
        return result
    if check:
        return {**result, **original, "changes": preview(work)}
    if result.get("ready") is False:
        return {**result, **original}
    if request_id:
        remember(work, request_id, action, params, result)
    if action == "deliver":
        work.store.commit(work, prepare=partial(delivery.staging, work, request_id))
        return delivery.recover(work.store, request_id)
    work.store.commit(work)
    if action == "resume":
        return status.resumed(work, call, result)
    return result


def execute(store, request, *, request_id=None, check=False, stage=None, instance=None):
    if not isinstance(request, Request) or not isinstance(request.action, str):
        raise InvalidRequest("expected a request with a string action", field="action")
    if not isinstance(request.params, Mapping):
        raise InvalidRequest("expected a mapping", action=request.action, field="params")
    if stage and store.actor != "main":
        raise PermissionDenied("stage inspection requires the main session")
    with domain_errors(request.action):
        if request_id is not None:
            request_id = nonempty(request_id)
        frozen = Request(request.action, deepcopy(dict(request.params)))
        if store.actor != "main" and request.action == "context":
            CONTEXT.validate_options("context", request_id, check, stage, store.revision)
            params = CONTEXT.normalize(frozen, None)
            data = wait_bound(store, params["wait_bound"])
            store.check_revision(data["revision"])
            if result := member_snapshot(store, data):
                return result
            work = store.from_snapshot(data)
        else:
            work = store.load(frozen)
        for attempt in range(10):
            target = target_stage(work.data, stage, request.action, frozen.params.get("assignment"))
            if instance and target["instance_id"] != instance:
                # A committed transition moved the work item away from its own originating instance.
                saved = work.data["requests"].get(request_id) if work.actor.primary and not check else None
                if request.action != "transition" or not saved or saved["instance_id"] != instance:
                    raise InvalidState("target instance changed", stage=target["id"])
            instance = target["instance_id"]
            if target is not work.stage:
                work.attach(target)
            try:
                result = evaluate(work, frozen, request_id, check, stage)
            except ConcurrentChange:
                time.sleep(0.01 * (attempt + 1))
                work = store.load(frozen)
                continue
            # Only expose live instructions. A replay can refer to a stage that has since closed.
            if (frozen.action == "transition" and not check and work.data["status"] == "active"
                    and result.get("to_stage") == work.stage["id"]):
                task = work.model.context(work)
                fields = ("instructions", "actions", "guidance", "missing", "missing_by_target")
                result.update({key: task[key] for key in fields if key in task})
            return result
    raise InvalidState("concurrent update, retry against the latest revision")
