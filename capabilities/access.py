"""Apply the declared limits for the current actor."""

from ..kernel.capabilities import require_capability
from ..kernel.errors import InvalidState, PermissionDenied


def authorize(work, action, *, read_only=False, cleanup=False):
    rule = work.registry.rule(action)
    require_capability(work, action, rule.use)
    if action not in work.permissions:
        raise PermissionDenied(f"{work.model.name}: {work.actor['identity']} cannot {action}")
    if work.assignment and rule.primary:
        raise PermissionDenied("main session required")
    if rule.feature:
        try:
            work.host.require(rule.feature)
        except ValueError as error:
            raise PermissionDenied(str(error), action=action) from error
    if read_only or cleanup:
        return
    status = work.data["status"]
    if not rule.any_status and (status in ("complete", "cancelled") or (status != "active" and not rule.recovery)):
        raise InvalidState(f"work item is {status}", action=action, status=status)
    if rule.guard:
        rule.guard(work, action)
    if work.assignment and not rule.recovery:
        for ref in work.artifacts.active_inputs(work.assignment):
            if work.artifacts.stale([ref]):
                raise InvalidState(f"assignment input is stale: {ref}", action=action, ref=ref)
