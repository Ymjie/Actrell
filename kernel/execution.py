"""Validate, authorize and atomically commit architecture API calls."""

import time
from collections.abc import Mapping
from copy import deepcopy
from functools import partial

from .access import authorize_caller, check_availability, lookup
from .batch import normalize_rows
from .contracts import Call, Request
from .errors import InvalidRequest, InvalidState, domain_errors
from .idempotency import remember, replay
from .store import ConcurrentChange
from .values import nonempty


def evaluate(store, request, request_id, check):
    data = store.read()
    model = store.model(data)
    spec = lookup(model, request.action)
    store.resuming = spec.resuming
    spec.validate_options(request.action, request_id, check, store.revision)
    params = spec.normalize(request, request_id)
    call = Call(request.action, params, request_id)

    if store.actor != "main" and (entry := getattr(model, "entry", None)):
        data, response = entry(store, data, call)
        if response is not None:
            store.check_revision(data["revision"])
            return response

    work = store.from_snapshot(data, call)
    authorize_caller(work, request.action, spec, observation=True)
    if spec.normalize_row:
        params["rows"] = normalize_rows(work, request.action, params["rows"], spec.normalize_row)
    if saved := replay(work, None if check else request_id, request.action, params):
        result = dict(saved["result"])
        if spec.on_replay:
            result = spec.on_replay(work, call, result)
        result.update(reused=True, committed_revision=saved["revision"])
        return work.response(**result)

    check_availability(work, request.action, spec, call)
    original = work.response()
    result = spec.handler(work, call)
    if spec.mode != "write":
        return result
    if check:
        return {**result, **original, "changes": work.changes}
    if work.discarded:
        return {**result, **original}

    if request_id:
        remember(work, request_id, request.action, params, result)
    prepare = partial(spec.before_commit, work, request_id) if spec.before_commit else None
    store.commit(work, prepare=prepare)
    if spec.after_commit:
        return spec.after_commit(work, call, result)
    return result


def execute(store, request, *, request_id=None, check=False):
    if not isinstance(request, Request) or not isinstance(request.action, str):
        raise InvalidRequest("expected a request with a string action", field="action")
    if not isinstance(request.params, Mapping):
        raise InvalidRequest("expected a mapping", action=request.action, field="params")
    if type(check) is not bool:
        raise InvalidRequest("expected a boolean", action=request.action, field="check")
    with domain_errors(request.action):
        if request_id is not None:
            request_id = nonempty(request_id)
        frozen = Request(request.action, deepcopy(dict(request.params)))
        for attempt in range(10):
            try:
                return evaluate(store, frozen, request_id, check)
            except ConcurrentChange:
                time.sleep(0.01 * (attempt + 1))
    raise InvalidState("concurrent update, retry against the latest revision")
