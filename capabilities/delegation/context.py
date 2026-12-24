"""Actor-scoped task information and available targets."""

from ...kernel.declarations import names
from ...kernel.errors import PermissionDenied
from ...kernel.access import authorize
from ...kernel.policy import invoke
from .identity import remaining_capacity
from .tasks import member_task


def check_capacity(work, action):
    if not work.model.roles:
        raise PermissionDenied("no delegatable roles")
    for field in ("remaining_slots", "remaining_depth"):
        if remaining_capacity(work, field) == 0:
            raise PermissionDenied(f"host reports zero {field}")


def has_children(work, key):
    return any(
        item["parent"] == key and item["status"] in ("prepared", "bound")
        for item in work.ext("delegation")["assignments"].values()
    )


def targets(work, action, parents):
    actor = work.actor.id
    for key, item in work.ext("delegation")["assignments"].items():
        if item["instance_id"] != work.stage["instance_id"]:
            continue
        if actor != item["parent"] and (work.assignment or action in ("handoff", "receive")):
            continue
        if action in ("withdraw", "handoff") and key in parents:
            continue
        if item["status"] == "prepared" and action in ("withdraw", "bind"):
            yield key
        if item["status"] == "bound" and action in ("session", "withdraw", "handoff", "receive"):
            yield key


def target_fields(work, action, eligible):
    data = work.data
    if action == "handoff":
        if "replies" not in work.uses:
            return dict.fromkeys(eligible, "summary")
        received = {item["assignment_id"] for item in data["extensions"]["delegation"]["replies"].values() if not item["late"]}
        return {key: "reply_id" if key in received else "summary" for key in eligible}
    if action == "withdraw":
        return {key: "session_id" if data["extensions"]["delegation"]["assignments"][key]["status"] == "bound" else None for key in eligible}
    if action == "bind":
        return {key: "thread_id" if data["extensions"]["delegation"]["assignments"][key].get("launch", {}).get("thread_id") else None
                for key in eligible}
    return {}


def context(work, *, brief=False):
    data, model, member = work.data, work.model, work.assignment
    guidance = invoke(work, "guidance") or {}
    candidates = names(guidance.pop("actions", work.permissions), "guidance actions")
    limits = guidance.pop("limits", {})
    if not isinstance(limits, dict):
        raise ValueError("invalid guidance")
    actions, blocked, missing, available_targets = [], {}, {}, {}
    missing_by_target = {}
    parents = None
    for action in work.permissions:
        extension = action.startswith("coord:")
        if action not in work.registry.actions and not extension:
            continue
        if action not in candidates:
            continue
        spec = work.registry.contract(model, action)
        try:
            authorize(work, action, read_only=spec.mode == "read")
            if action in ("session", "withdraw", "handoff", "bind", "receive"):
                if parents is None:
                    parents = {item["parent"] for item in data["extensions"]["delegation"]["assignments"].values()
                               if item["status"] in ("prepared", "bound")}
                eligible = list(targets(work, action, parents))
                if not eligible:
                    continue
                available_targets[action] = eligible
        except ValueError as exc:
            blocked[action] = str(exc)
            continue
        actions.append(action)
        if brief and not extension and not member:
            continue
        required = [key for key, field in spec.fields.items() if field.required]
        required.extend(spec.required_options)
        if action in available_targets:
            extra = target_fields(work, action, available_targets[action])
            common = set(extra.values())
            if len(common) > 1:
                missing_by_target[action] = {key: [field] if field else [] for key, field in extra.items()}
            elif common:
                required.extend(common - {None})
        if action == "evidence":
            required.append("criterion" if work.criteria else "refs")
        if required:
            missing[action] = required
    delegation = {
        **limits, "allowed": "delegate" in actions,
        "reason": blocked.get("delegate", guidance.get("wait")), "remaining_depth": remaining_capacity(work, "remaining_depth"),
        "remaining_slots": remaining_capacity(work, "remaining_slots"),
    }
    result = {
        "actor": {"id": work.actor.id, "identity": work.actor.identity}, "actions": actions, "blocked": blocked, "missing": missing,
        "required_features": work.stage["features"], "work_requirements": work.stage["work_requirements"],
        "stage_requirements": work.stage["stage_requirements"],
        "architecture": {k: work.stage[k] for k in ("version", "chosen_by", "instance_id", "reason", "uses", "required_uses")},
        "roles": list(model.roles) if delegation["allowed"] else [], "delegation": delegation,
        "constraints": data["extensions"]["delegation"]["constraints"], "guidance": guidance,
    }
    if available_targets:
        result["targets"] = available_targets
    if missing_by_target:
        result["missing_by_target"] = missing_by_target
    result["architecture"]["id"] = model.name
    if member:
        member_task(work, result)
    else:
        result.update(
            workspace=data["extensions"]["provenance"]["workspace"], expected=data["extensions"]["provenance"]["expected"], delivery_dir=data["extensions"]["delivery"]["delivery_dir"],
            acceptance=work.criteria, outcome=data["extensions"]["delegation"]["outcome"],
            current={},
        )
        if "provenance" in work.uses:
            result["current"] = {key: ref for key, ref in data["extensions"]["provenance"]["latest"].items()
                                 if work.artifacts.in_stage(data["extensions"]["provenance"]["artifacts"][ref])}
    if brief or member:
        result["architecture"] = {"id": model.name, "instance_id": work.stage["instance_id"]}
        for field in ("required_features", "work_requirements", "stage_requirements", "roles", "constraints",
                      "guidance", "expected", "delivery_dir", "supersede", "task_key"):
            if not result.get(field):
                result.pop(field, None)
        if "delegate" not in work.permissions:
            result.pop("delegation")
    if not brief:
        result["instructions"] = model.instructions(member["role"] if member else None)
        result["allowed"] = sorted(work.host.allowed)
        result["extensions"] = {key: spec for key, spec in model.actions.items() if f"coord:{key}" in actions}
    return result
