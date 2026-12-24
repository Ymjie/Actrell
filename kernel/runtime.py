"""Validate, evaluate, and atomically commit one request against an instance."""

import time
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from functools import partial

from .access import apply_operations, authorize
from .contracts import ActionCall, Decision, Plan, Request, Route
from .errors import InvalidRequest, InvalidState, PermissionDenied, domain_errors
from .idempotency import remember, replay
from .policy import decide, observe
from .schema import ActionSpec
from .stages import TRANSITION
from .state import Draft
from .store import ConcurrentChange, Store
from .values import nonempty, plain


@dataclass(frozen=True, slots=True)
class Invocation:
    action: str
    params: dict
    spec: ActionSpec
    route: Route
    request_id: str | None
    stage: str | None


def request_contract(work: Draft, action: str, stage: str | None) -> ActionSpec:
    spec = work.registry.actions.get(action)
    if stage:
        if not work.actor.primary:
            raise PermissionDenied("stage inspection requires the primary actor")
        if stage not in work.data["stages"]:
            raise InvalidState(f"unknown stage {stage!r}", stage=stage)
        if spec is None or spec.bind_stage:
            work.attach(work.data["stages"][stage])
    if action == "transition" and spec is None:
        return TRANSITION
    return work.registry.contract(work.model, action)


def validate(work: Draft, request: Request, request_id, check, stage) -> Invocation:
    action = request.action
    spec = request_contract(work, action, stage)
    spec.validate_options(action, request_id, check, stage, work.store.revision)
    params = spec.normalize(request, request_id)
    route = spec.route(work, action, params) if spec.route else Route()
    work.registry.validate_uses(work, action, params)
    if spec.normalize_rows:
        params["rows"] = spec.normalize_rows(work, action, params["rows"])
    return Invocation(action, params, spec, route, request_id, stage)


def reused(work: Draft, call: Invocation, saved):
    result = dict(saved["result"])
    if call.spec.replay:
        args = ActionCall(call.action, call.params, call.spec.mode, call.request_id)
        result = call.spec.replay(work, args, result)
    result.update(reused=True, committed_revision=saved["revision"], committed_stage=saved["stage"])
    return work.response(**result)


def preview_changes(work: Draft):
    filters = [plugin.preview for plugin in work.registry.plugins.values() if plugin.preview]
    for stage, changes in work.changes.items():
        for change in changes:
            details = plain(change.details)
            for project in filters:
                details = project(work, change.event, details)
            yield {"stage": stage, "event": change.event, **details}


def evaluate(work: Draft, request: Request, request_id=None, check=False, stage=None):
    call = validate(work, request, request_id, check, stage)
    spec, route, action = call.spec, call.route, call.action
    if saved := replay(work, None if check else request_id, action, call.params):
        return reused(work, call, saved)
    permission = route.permission or action
    rule = work.registry.rule(permission) if route.permission else spec.access
    authorize(work, permission, rule=rule, read_only=spec.mode == "read", cleanup=route.cleanup)
    plan = spec.plan(work, call.params) if spec.plan else Plan(call.params)
    original = work.response()
    skip = route.skip_policy or (rule.public and spec.mode == "read")
    decision = Decision() if skip else decide(work, Request(action, plan.details))
    if decision.operations and (spec.mode != "write" or work.stage["id"] != work.data["current_stage"]):
        raise ValueError("read-only requests cannot perform operations")
    if spec.operations_first:
        apply_operations(work, decision.operations, call.action)
    args = ActionCall(call.action, call.params, spec.mode, call.request_id, call.stage, plan.context, decision.result)
    result = spec.handler(work, args)
    if not spec.operations_first and decision.operations and not result.get("reused"):
        apply_operations(work, decision.operations, call.action)
        result.update(work.response())
    if not spec.extension and decision.result:
        result["decision"] = decision.result
    if spec.mode != "write":
        return result
    ready = result.get("ready") is not False
    if ready:
        observe(work)
    if check:
        return {**result, **original, "changes": list(preview_changes(work))}
    if not ready:
        return {**result, **original}
    if request_id:
        remember(work, request_id, action, call.params, result)
    prepare = partial(spec.prepare, work, request_id) if spec.prepare else None
    work.store.commit(work, prepare=prepare)
    if spec.after_commit:
        return spec.after_commit(work, args, result)
    return result


def execute(store: Store, request: Request, *, request_id=None, check=False, stage=None, instance=None):
    if not isinstance(request, Request) or not isinstance(request.action, str):
        raise InvalidRequest("expected a request with a string action", field="action")
    if not isinstance(request.params, Mapping):
        raise InvalidRequest("expected a mapping", action=request.action, field="params")
    if instance is not None and (request.action in store.registry.actions or request.action == "transition"):
        raise InvalidRequest("only extensions support instance binding", action=request.action, field="instance_id")
    with domain_errors(request.action):
        if request_id is not None:
            request_id = nonempty(request_id)
        frozen = Request(request.action, deepcopy(dict(request.params)))
        for attempt in range(10):
            work = store.load(frozen)
            target = work.data["stages"].get(stage or work.stage["id"])
            if target and instance and target["instance_id"] != instance and (request.action != "transition" or check):
                raise InvalidState("target instance changed", stage=target["id"])
            if target:
                instance = target["instance_id"]
            try:
                return evaluate(work, frozen, request_id, check, stage)
            except ConcurrentChange:
                time.sleep(0.01 * (attempt + 1))
    raise InvalidState("concurrent update, retry against the latest revision")
