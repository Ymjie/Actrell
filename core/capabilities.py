"""Optional stage capabilities, independent of role grants and host features."""

from ..kernel.declarations import CatalogError, names
from ..kernel.errors import PermissionDenied

CAPABILITIES = frozenset({"provenance", "evidence", "delivery", "replies"})
ACTION_USES = {
    "add-input": "provenance",
    "publish": "provenance",
    "artifacts": "provenance",
    "grant-inputs": "provenance",
    "use-child-outputs": "provenance",
    "evidence": "evidence",
    "deliver": "delivery",
    "receive": "replies",
}
SELECTION_USES = {"deliver": "provenance", "delivery": "delivery"}
PARAMETER_USES = {
    "status": SELECTION_USES,
    "finish": SELECTION_USES,
    "transition": {"carry": "provenance"},
    "delegate": {key: "provenance" for key in ("input", "supersede", "output_dir", "outputs")},
    "handoff": {"ref": "provenance", "reply_id": "replies", "message": "replies", "turn_id": "replies"},
    "evidence": {"refs": "provenance"},
}


def declared_uses(config, name):
    uses = names(config.get("uses", []), f"{name}: uses")
    if unknown := set(uses) - CAPABILITIES:
        raise CatalogError(f"{name}: unknown uses: {sorted(unknown)}")
    if len(uses) != len(set(uses)):
        raise CatalogError(f"{name}: duplicate entry in uses")
    if "delivery" in uses and "provenance" not in uses:
        raise CatalogError(f"{name}: delivery requires provenance in uses")
    if config.get("default_criterion") and "evidence" not in uses:
        raise CatalogError(f"{name}: default_criterion requires evidence in uses")
    permissions = config.get("permissions", {})
    if not isinstance(permissions, dict):
        raise CatalogError(f"{name}: expected a permission map")
    for role, actions in permissions.items():
        for action in names(actions, "permissions"):
            capability = ACTION_USES.get(action)
            if capability and capability not in uses:
                raise CatalogError(f"{name}: {role} permission {action} requires {capability} in uses")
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


def require_capability(work, action, capability):
    if capability and capability not in work.uses:
        raise PermissionDenied(f"{work.architecture.name}: {action} requires {capability} in uses", action=action)


def disabled_fields(uses, action):
    for key, capability in PARAMETER_USES.get(action, {}).items():
        if capability not in uses:
            yield key, capability


def check_request_uses(work, action, params):
    require_capability(work, action, ACTION_USES.get(action))
    for key, capability in disabled_fields(work.uses, action):
        rows = params["rows"] if action == "evidence" else (params,)
        if any(row[key] for row in rows):
            require_capability(work, action, capability)
