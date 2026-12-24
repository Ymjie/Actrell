"""Apply the declared limits for the current actor."""

from collections.abc import Mapping

from .contracts import Operation
from .values import freeze, plain
from .capabilities import require_capability
from .errors import InvalidState, PermissionDenied


def authorize(work, action, *, read_only=False, cleanup=False, rule=None):
    rule = rule or work.registry.rule(action)
    require_capability(work, action, rule.use)
    if not rule.public and action not in work.permissions:
        raise PermissionDenied(f"{work.model.name}: {work.actor.identity} cannot {action}")
    if not work.actor.primary and rule.primary:
        raise PermissionDenied("primary actor required")
    if rule.feature and rule.feature not in work.actor.features:
        raise PermissionDenied(f"unavailable feature: {rule.feature}", action=action)
    if read_only or cleanup:
        return
    status = work.data["status"]
    if not rule.any_status and (status in ("complete", "cancelled") or (status != "active" and not rule.recovery)):
        raise InvalidState(f"work item is {status}", action=action, status=status)
    if rule.guard:
        rule.guard(work, action)
    if not rule.recovery:
        for plugin in work.registry.plugins.values():
            if plugin.guard:
                plugin.guard(work, action)


def apply_operations(work, operations: tuple[Operation, ...], action: str):
    for operation in operations:
        if not isinstance(operation, Operation) or not isinstance(operation.payload, Mapping):
            raise ValueError("invalid operation")
        plugin = work.registry.plugins.get(operation.capability)
        spec = plugin.operations.get(operation.op) if plugin else None
        if not spec:
            raise ValueError(f"unknown operation: {operation.capability}.{operation.op}")
        authorize(work, operation.op)
        spec.handler(work, freeze(plain(operation.payload)), action)
