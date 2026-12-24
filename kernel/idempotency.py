"""Bind a request to one actor, normalized payload and originating instance."""

from copy import deepcopy

from .errors import RequestConflict
from .state import Draft
from .values import nonempty, signature


def replay(work: Draft, request_id: str | None, action: str, payload: dict):
    table = work.data["requests"] if work.actor.primary else work.data["member_requests"].get(work.actor.id, {})
    saved = table.get(nonempty(request_id)) if request_id else None
    if saved is None:
        work.check_revision()
        return None
    if saved["actor"] != work.actor.id or saved["action"] != action:
        raise RequestConflict(request_id, "action", action=action)
    if saved["signature"] != signature(payload):
        raise RequestConflict(request_id, "parameters", action=action)
    if saved["instance_id"] != work.data["stages"][saved["stage"]]["instance_id"]:
        raise RequestConflict(request_id, "instance", action=action)
    if action == "transition":
        if work.store.revision != saved["revision"] - 1:
            raise RequestConflict(request_id, "revision", action=action)
    elif saved["instance_id"] != work.stage["instance_id"]:
        raise RequestConflict(request_id, "instance", action=action)
    return saved


def remember(work: Draft, request_id: str, action: str, payload: dict, result: dict):
    work.data["revision"] = work.base_revision + 1
    result["revision"] = work.data["revision"]
    result.setdefault("reused", False)
    table = work.data["requests"]
    if not work.actor.primary:
        table = work.data["member_requests"].setdefault(work.actor.id, {})
    stage = work.initial_stage if action == "transition" else work.stage["id"]
    table[nonempty(request_id)] = {
        "action": action, "actor": work.actor.id, "stage": stage,
        "instance_id": work.data["stages"][stage]["instance_id"], "signature": signature(payload),
        "revision": work.data["revision"], "result": deepcopy(result),
    }
