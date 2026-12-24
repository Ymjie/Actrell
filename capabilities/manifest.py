"""Optional stage capabilities, independent of role grants and host features."""

from ..kernel.declarations import DeclarationError, names
from ..kernel.capabilities import require_capability

CAPABILITIES = frozenset({"provenance", "evidence", "delivery", "replies"})


def validate_uses(config, name, registry):
    uses = names(config.get("uses", []), f"{name}: uses")
    if unknown := set(uses) - CAPABILITIES:
        raise DeclarationError(f"{name}: unknown uses: {sorted(unknown)}")
    if len(uses) != len(set(uses)):
        raise DeclarationError(f"{name}: duplicate entry in uses")
    if "delivery" in uses and "provenance" not in uses:
        raise DeclarationError(f"{name}: delivery requires provenance in uses")
    if config.get("default_criterion") and "evidence" not in uses:
        raise DeclarationError(f"{name}: default_criterion requires evidence in uses")
    permissions = config.get("permissions", {})
    if not isinstance(permissions, dict):
        raise DeclarationError(f"{name}: expected a permission map")
    for role, actions in permissions.items():
        for action in names(actions, "permissions"):
            capability = registry.rule(action).use
            if capability and capability not in uses:
                raise DeclarationError(f"{name}: {role} permission {action} requires {capability} in uses")
    return uses


def required_uses(criteria, expected, delivery_dir, carry=()):
    required = set()
    if criteria:
        required.add("evidence")
    if expected or carry or delivery_dir:
        required.add("provenance")
    if delivery_dir:
        required.add("delivery")
    return required
