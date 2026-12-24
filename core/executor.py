"""Portable request evaluation, optimistic retries and atomic commits."""

import time
from collections.abc import Mapping
from copy import deepcopy

from . import acceptance, lifecycle, sessions
from .access import authorize
from .architectures import Decision, Request
from .capabilities import check_request_uses
from .policy import decide, observe, plain
from ..kernel.errors import InvalidRequest, InvalidState, PermissionDenied, domain_errors
from .requests import ACTIONS, contract
from .state import ConcurrentChange, WorkItem, nonempty


def activate(host, request, load_model, *, capacity=None):
    if not isinstance(request, Request) or request.action != "activate":
        raise InvalidRequest("expected an activation request", field="action")
    spec = ACTIONS["activate"]
    with domain_errors("activate"):
        return spec.handler(host, spec.normalize(request, None), load_model, capacity=capacity)


def member_context(store, request, request_id, check, stage):
    spec = ACTIONS["context"]
    spec.validate_options("context", request_id, check, stage, store.revision)
    params = spec.normalize(request, request_id)
    data = sessions.wait_bound(store, params["wait_bound"])
    store.check_revision(data["revision"])
    return member_snapshot(store, data) or spec.handler(store.from_snapshot(data), params)


def member_snapshot(store, data):
    item = data["assignments"][store.actor]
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


def preflight(work, args):
    stage = args["stage"]
    check = None
    if not stage and not work.assignment and work.data["status"] == "active":
        if args["deliver"] or args["delivery"] or (args["brief"] and "finish" in work.permissions):
            # Status describes committed facts even if preflight would close assignments.
            data = dict(work.data)
            data["stages"] = {**data["stages"], work.initial_stage: dict(work.stage)}
            data["assignments"] = deepcopy(data["assignments"])
            draft = WorkItem(work.store, data, work.architecture, host=work.host)
            draft.artifacts.files = work.artifacts.files
            finish = Request("finish", {"deliver": args["deliver"], "delivery": args["delivery"]})
            try:
                check = evaluate(draft, finish, None, True, None)
            except ValueError as exc:
                if args["deliver"] or args["delivery"]:
                    raise
                check = {"gaps": [str(exc)]}
            for key in work.response():
                check.pop(key, None)
    return check


def resume(work, args, pending):
    for key in pending:
        from . import delivery

        delivery.recover(work.store, key)
    return lifecycle.status(work.store.load(), args)


def replay(work, saved, action, key, params):
    if action == "deliver":
        from . import delivery

        result = delivery.replay(work, key)
    else:
        result = dict(saved["result"])
    if action == "resume":
        result = resume(work, {**params, "command": action}, result["pending"])
    if action in ACTIONS and ACTIONS[action].batch:
        from . import registration

        result["valid"] = registration.replay_valid(work, action, result, key)
    result.update(reused=True, committed_revision=saved["revision"], committed_stage=saved["stage"])
    return work.response(**result)


def assignment_target(work, action, params):
    if action == "receive":
        assignment = work.data["assignments"].get(params["assignment"])
        if assignment and assignment["status"] in ("returned", "withdrawn"):
            work.attach(work.data["stages"][assignment["stage"]])
            return True
        return False
    if action not in ("session", "withdraw", "bind", "handoff") or work.assignment:
        return False
    record = work.data["assignments"].get(params["assignment"])
    if not record:
        return False
    cleanup = bool(record.get("host_cleanup")) and action in ("session", "withdraw")
    if cleanup or record["status"] == "returned" and action in ("bind", "handoff"):
        work.attach(work.data["stages"][record["stage"]])
    return cleanup


def plan_request(work, action, params, mode, cleanup):
    if action == "host:launch":
        if work.store.source != "host":
            raise PermissionDenied("host observation required")
        authorize(work, "bind")
        return Decision(), None
    terminal_resume = action == "resume" and work.data["status"] in ("complete", "cancelled")
    authorize(work, action, read_only=mode == "read" or terminal_resume, cleanup=cleanup)
    if action == "receive" and cleanup:
        return Decision(), None
    if action == "handoff" and params.get("message") is not None:
        authorize(work, "receive")
    selection = None
    details = params
    if action == "finish":
        selection = acceptance.final_selection(work, params["deliver"], params["delivery"])
        details = {"deliver": selection.deliver, "delivery": selection.delivery_ids}
    elif action == "deliver":
        details = {**params, "deliver": [value.partition("=")[0] for value in params["ref"]]}
    elif action == "delegate":
        details = {**params, "identity": work.architecture.identity(params["role"])}
    decision = Decision() if terminal_resume else decide(work, Request(action, details))
    if (mode != "write" or work.stage["id"] != work.data["current_stage"]) and decision.operations:
        raise ValueError("read-only requests cannot perform operations")
    return decision, selection


def commit(work, action, request_id, params, args, result):
    if request_id:
        work.data["revision"] = work.base_revision + 1
        result["revision"] = work.data["revision"]
        result.setdefault("reused", False)
        work.remember(request_id, action, params, result)
    if action == "deliver":
        from . import delivery

        receipt = work.data["deliveries"][request_id]
        try:
            work.store.commit(work, prepare=lambda: delivery.prepare_staging(receipt))
        except BaseException:
            if "folder_id" in receipt and request_id not in work.store.read()["deliveries"]:
                delivery.discard_staging(receipt)
            raise
        return delivery.recover(work.store, request_id)
    work.store.commit(work)
    if action == "resume":
        return resume(work, args, result["pending"])
    return result


def preview_changes(work):
    for stage, changes in work.changes.items():
        for change in changes:
            details = plain(change.details)
            if work.assignment and change.event == "publish":
                details["sources"] = [ref for ref in details["sources"]
                                      if work.artifacts.visible(work.artifacts.items[ref])]
            yield {"stage": stage, "event": change.event, **details}


def request_contract(work, action, stage):
    if stage and work.assignment:
        raise PermissionDenied("stage inspection requires the main session")
    if stage and stage not in work.data["stages"]:
        raise InvalidState(f"unknown stage {stage!r}", stage=stage)
    if stage and (action.startswith("coord:") or action == "team"):
        work.attach(work.data["stages"][stage])
    return contract(work.architecture, action)


def evaluate(work, request, request_id, check, stage):
    action = request.action
    extension = action.startswith("coord:")
    spec = request_contract(work, action, stage)
    spec.validate_options(action, request_id, check, stage, work.store.revision)
    params = spec.normalize(request, request_id)
    cleanup = assignment_target(work, action, params)
    check_request_uses(work, action, params)
    if spec.mode == "read" and not extension:
        work.check_revision()
        args = {**params, "command": action, "stage": stage}
        if action == "status":
            args["preflight"] = preflight(work, args)
        return spec.handler(work, args)
    if spec.batch:
        from . import registration

        params["rows"] = registration.normalize_rows(work, action, params["rows"])
    if check:
        work.check_revision()
    elif saved := work.replay(request_id, action, params):
        return replay(work, saved, action, request_id, params)
    decision, selection = plan_request(work, action, params, spec.mode, cleanup)
    args = {**params, "command": action, "request_id": request_id, "selection": selection, "result": decision.result}
    if spec.mode == "read":
        return spec.handler(work, args)
    original = work.response()
    # A boundary must see the proposed closures before checking outstanding work.
    boundary = action in ("transition", "finish", "deliver", "cancel", "block")
    if boundary:
        sessions.apply_operations(work, decision.operations, delivery=action == "deliver")
    result = spec.handler(work, args)
    if not boundary and decision.operations and not (action in ("handoff", "receive") and result.get("reused")):
        sessions.apply_operations(work, decision.operations)
        result.update(work.response())
    if action.startswith("coord:"):
        work.changed("coord", action=action, params=params, result=decision.result)
        result.update(work.response())
    elif decision.result:
        result["decision"] = decision.result
    if work.closed:
        result["close_assignments"] = dict(work.closed)
    if check:
        if result.get("ready") is not False:
            observe(work)
        return {**result, **original, "changes": list(preview_changes(work))}
    if result.get("ready") is False:
        return {**result, **original}
    if spec.mode == "proposal":
        return result
    return commit(work, action, request_id, params, args, result)


def execute(store, request, *, request_id=None, check=False, stage=None, instance=None):
    """Retry a structured request against the same target instance."""
    if not isinstance(request, Request) or not isinstance(request.action, str):
        raise InvalidRequest("expected a request with a string action", field="action")
    if not isinstance(request.params, Mapping):
        raise InvalidRequest("expected a mapping", action=request.action, field="params")
    if instance is not None and not request.action.startswith("coord:"):
        raise InvalidRequest("only extensions support instance binding", action=request.action, field="instance_id")
    with domain_errors(request.action):
        if request_id is not None:
            request_id = nonempty(request_id)
        frozen = Request(request.action, deepcopy(dict(request.params)))
        return attempt_request(store, frozen, request_id, check, stage, instance)


def attempt_request(store, request, request_id, check, stage, instance):
    if request.action == "context" and store.actor != "main":
        return member_context(store, request, request_id, check, stage)
    reply_for = request.params.get("assignment") if request.action == "receive" else None
    for attempt in range(10):
        work = store.load(reply_for=reply_for)
        target = work.data["stages"].get(stage or work.stage["id"])
        if target and instance and target["instance_id"] != instance:
            if request.action != "transition" or check:
                raise InvalidState("target architecture instance changed", stage=target["id"])
        if target:
            instance = target["instance_id"]
        try:
            return evaluate(work, request, request_id, check, stage)
        except ConcurrentChange:
            time.sleep(0.01 * (attempt + 1))
    raise ValueError("concurrent update, retry against the latest revision")
