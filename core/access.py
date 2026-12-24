"""Action eligibility and host-independent, actor-scoped task information."""

from ..kernel.declarations import names
from .capabilities import ACTION_USES, require_capability
from ..kernel.errors import InvalidState, PermissionDenied
from .policy import invoke
from .tasks import member_task

MAIN_ONLY = {"add-input", "finish", "transition", "deliver", "resume", "block", "cancel", "decide"}
RECOVERY = {"session", "withdraw", "handoff", "receive", "resume", "cancel", "close-assignment"}


def authorize(work, action, *, read_only=False, cleanup=False):
    def require(feature):
        try:
            work.host.require(feature)
        except ValueError as error:
            raise PermissionDenied(str(error), action=action) from error

    require_capability(work, action, ACTION_USES.get(action))
    if action not in work.permissions:
        raise PermissionDenied(f"{work.architecture.name}: {work.actor['identity']} cannot {action}")
    if work.assignment and (action in MAIN_ONLY or action.startswith("native:")):
        raise PermissionDenied("main session required")
    if action in ("add-input", "publish", "deliver"):
        require("local-files")
    if action == "session":
        require("control")
    if action.startswith("native:"):
        require("native-sync")
    if read_only or cleanup or action in ("native:get", "resume"):
        return
    status = work.data["status"]
    if action == "native:complete":
        if status != "complete" or not work.data["native"]:
            raise PermissionDenied("finish the work item and verify its native ID before syncing")
        return
    if status in ("complete", "cancelled") or (status != "active" and action not in RECOVERY):
        raise InvalidState(f"work item is {status}", action=action, status=status)
    if action == "native:create" and work.data["native"]:
        raise InvalidState("native ID already bound")
    if action == "deliver" and not work.data["delivery_dir"]:
        raise InvalidState("missing delivery directory")
    if action == "evidence" and not work.criteria and "provenance" not in work.uses:
        raise InvalidState("text evidence requires an acceptance criterion")
    if action in ("delegate", "bind", "grant-inputs"):
        require("delegation")
    if action == "delegate":
        if not work.architecture.roles:
            raise PermissionDenied("no delegatable roles")
        for field in ("remaining_slots", "remaining_depth"):
            if work.remaining_capacity(field) == 0:
                raise PermissionDenied(f"host reports zero {field}")
    if work.assignment:
        if action == "publish" and not work.assignment["output_dir"]:
            raise PermissionDenied("read-only assignment")
        if action not in RECOVERY:
            for ref in work.artifacts.active_inputs(work.assignment):
                if work.artifacts.stale([ref]):
                    raise InvalidState(f"assignment input is stale: {ref}", action=action, ref=ref)


def has_children(work, key):
    return any(
        item["parent"] == key and item["status"] in ("prepared", "bound")
        for item in work.data["assignments"].values()
    )


def targets(work, action, parents):
    actor = work.actor["id"]
    for key, item in work.data["assignments"].items():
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
        received = {item["assignment_id"] for item in data["replies"].values() if not item["late"]}
        return {key: "reply_id" if key in received else "summary" for key in eligible}
    if action == "withdraw":
        return {key: "session_id" if data["assignments"][key]["status"] == "bound" else None for key in eligible}
    if action == "bind":
        return {key: "thread_id" if data["assignments"][key].get("launch", {}).get("thread_id") else None
                for key in eligible}
    return {}


def context(work, *, brief=False):
    from .requests import ACTIONS, contract

    data, model, member = work.data, work.architecture, work.assignment
    guidance = invoke(work, "guidance") or {}
    candidates = names(guidance.pop("actions", work.permissions), "guidance actions")
    limits = guidance.pop("limits", {})
    if guidance.keys() - {"steps", "wait", "reply", "role_constraints"} or not isinstance(limits, dict):
        raise ValueError("invalid guidance")
    actions, blocked, missing, available_targets = [], {}, {}, {}
    missing_by_target = {}
    parents = None
    for action in work.permissions:
        extension = action.startswith("coord:")
        if action not in ACTIONS and not extension:
            continue
        if action not in candidates:
            continue
        spec = contract(model, action)
        try:
            authorize(work, action, read_only=spec.mode == "read")
            if action in ("session", "withdraw", "handoff", "bind", "receive"):
                if parents is None:
                    parents = {item["parent"] for item in data["assignments"].values()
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
        "reason": blocked.get("delegate", guidance.get("wait")), "remaining_depth": work.remaining_capacity("remaining_depth"),
        "remaining_slots": work.remaining_capacity("remaining_slots"),
    }
    result = {
        "actor": work.actor, "actions": actions, "blocked": blocked, "missing": missing,
        "required_features": work.stage["features"], "work_requirements": data["requirements"],
        "stage_requirements": work.stage["stage_requirements"],
        "architecture": {k: work.stage[k] for k in ("version", "chosen_by", "instance_id", "reason", "uses", "required_uses")},
        "roles": list(model.roles) if delegation["allowed"] else [], "delegation": delegation,
        "constraints": data["constraints"], "guidance": guidance,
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
            workspace=data["workspace"], expected=data["expected"], delivery_dir=data["delivery_dir"],
            acceptance=work.criteria, outcome=data["outcome"],
            current={},
        )
        if "provenance" in work.uses:
            result["current"] = {key: ref for key, ref in data["latest"].items()
                                 if work.artifacts.in_stage(data["artifacts"][ref])}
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
