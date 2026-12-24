"""Enforce the owning architecture's roles and the host and work limits."""

from ..kernel.errors import InvalidRequest, InvalidState, PermissionDenied


def command(model, action):
    if action not in model.commands:
        raise InvalidRequest(f"{model.name}: unknown action: {action}", action=action, field="action")
    return model.commands[action]


def authorize(work, action, *, late_reply=False):
    spec = command(work.model, action)
    if spec.internal and work.store.source != "host":
        raise PermissionDenied("host observation required")
    permission = "bind" if action == "host:launch" else action
    if not spec.public and permission not in work.permissions:
        raise PermissionDenied(f"{work.model.name}: {work.actor.identity} cannot {action}")
    if spec.feature and spec.feature not in work.host.allowed:
        raise PermissionDenied(f"unavailable feature: {spec.feature}", action=action)
    if late_reply:
        return
    if spec.mode != "read":
        status = work.data["status"]
        if not spec.any_status and (status in ("complete", "cancelled") or (status != "active" and not spec.recovery)):
            raise InvalidState(f"work item is {status}", action=action, status=status)
        if work.assignment and not spec.recovery:
            for ref in work.artifacts.active_inputs(work.assignment):
                if work.artifacts.stale([ref]):
                    raise InvalidState(f"assignment input is stale: {ref}", action=action, ref=ref)
    if spec.guard:
        spec.guard(work, action)
