"""Apply the architecture's caller declaration to one operation."""

from .errors import InvalidRequest, InvalidState, PermissionDenied


def lookup(model, name):
    if name not in model.commands:
        raise InvalidRequest(f"{model.name}: unknown action: {name}", action=name, field="action")
    return model.commands[name]


def authorize_caller(work, name, spec, *, observation=False):
    if spec.internal and work.store.source != "host":
        raise PermissionDenied("host observation required")
    if observation and work.store.source == "host" and not (spec.internal or spec.host):
        raise PermissionDenied("unsupported host observation")
    if not spec.public and work.actor.identity not in spec.roles:
        raise PermissionDenied(f"{work.model.name}: {work.actor.identity} cannot {name}")


def authorize(work, name):
    spec = lookup(work.model, name)
    authorize_caller(work, name, spec)
    check_availability(work, name, spec)


def check_availability(work, name, spec, call=None):
    """Check current conditions for a permitted caller after any replay."""
    if spec.feature and spec.feature not in work.host.allowed:
        raise PermissionDenied(f"unavailable feature: {spec.feature}", action=name)
    if spec.mode != "read":
        if policy := getattr(work.model, "authorize", None):
            if policy(work, spec, call):
                return
        status = work.data["status"]
        if not spec.any_status and (status in ("complete", "cancelled")
                                    or status != "active" and not spec.recovery):
            raise InvalidState(f"work item is {status}", action=name, status=status)
    if spec.guard:
        spec.guard(work, name)
