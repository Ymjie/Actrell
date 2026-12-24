"""Actor-scoped task information and available targets."""

from ...kernel.errors import PermissionDenied
from ...kernel.access import authorize
from ...kernel.policy import guidance_for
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
    data = work.ext("delegation")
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


def action_inputs(work, action, spec, eligible):
    required = [key for key, field in spec.fields.items() if field.required]
    required.extend(spec.required_options)
    if action == "evidence":
        required.append("criterion" if work.criteria else "refs")
    extra = target_fields(work, action, eligible) if eligible else {}
    common = set(extra.values())
    if len(common) > 1:
        return required, {key: [field] if field else [] for key, field in extra.items()}
    required.extend(common - {None})
    return required, {}


def available_actions(work, candidates, extensions, brief):
    actions, blocked, missing = [], {}, {}
    available_targets, missing_by_target = {}, {}
    parents = None
    for action in work.permissions:
        if action not in candidates or (action not in work.registry.actions and action not in extensions):
            continue
        spec = work.registry.contract(work.model, action)
        try:
            authorize(work, action, read_only=spec.mode == "read")
        except ValueError as exc:
            blocked[action] = str(exc)
            continue
        if action in ("session", "withdraw", "handoff", "bind", "receive"):
            if parents is None:
                parents = {item["parent"] for item in work.ext("delegation")["assignments"].values()
                           if item["status"] in ("prepared", "bound")}
            eligible = list(targets(work, action, parents))
            if not eligible:
                continue
            available_targets[action] = eligible
        actions.append(action)
        if brief and not spec.extension and not work.assignment:
            continue
        required, by_target = action_inputs(work, action, spec, available_targets.get(action))
        if by_target:
            missing_by_target[action] = by_target
        if required:
            missing[action] = required
    result = {"actions": actions, "blocked": blocked, "missing": missing}
    if available_targets:
        result["targets"] = available_targets
    if missing_by_target:
        result["missing_by_target"] = missing_by_target
    return result


def main_task(work, result):
    files = work.ext("provenance")
    result.update(
        workspace=files["workspace"], expected=files["expected"], delivery_dir=work.ext("delivery")["delivery_dir"],
        acceptance=work.criteria, outcome=work.ext("delegation")["outcome"], current={},
    )
    if "provenance" in work.uses:
        result["current"] = {key: ref for key, ref in files["latest"].items()
                             if work.artifacts.in_stage(files["artifacts"][ref])}


def compact(work, result):
    result["architecture"] = {"id": work.model.name, "instance_id": work.stage["instance_id"]}
    for field in ("required_features", "work_requirements", "stage_requirements", "roles", "constraints",
                  "guidance", "expected", "delivery_dir", "supersede", "task_key"):
        if not result.get(field):
            result.pop(field, None)
    if "delegate" not in work.permissions:
        result.pop("delegation")


def context(work, *, brief=False):
    model, member = work.model, work.assignment
    candidates, guidance = guidance_for(work)
    extensions = {work.registry.extension_name(key): key for key in model.actions}
    result = available_actions(work, candidates, extensions, brief)
    limits = guidance.get("limits")
    delegation = {
        **(limits if isinstance(limits, dict) else {}), "allowed": "delegate" in result["actions"],
        "reason": result["blocked"].get("delegate", guidance.get("wait")),
        "remaining_depth": remaining_capacity(work, "remaining_depth"),
        "remaining_slots": remaining_capacity(work, "remaining_slots"),
    }
    stage_fields = ("version", "chosen_by", "instance_id", "reason", "uses", "required_uses")
    result.update(
        actor={"id": work.actor.id, "identity": work.actor.identity}, guidance=guidance,
        required_features=work.stage["features"], work_requirements=work.stage["work_requirements"],
        stage_requirements=work.stage["stage_requirements"], constraints=work.ext("delegation")["constraints"],
        architecture={"id": model.name, **{key: work.stage[key] for key in stage_fields}},
        roles=list(model.roles) if delegation["allowed"] else [], delegation=delegation,
    )
    if member:
        member_task(work, result)
    else:
        main_task(work, result)
    if brief or member:
        compact(work, result)
    if not brief:
        result["instructions"] = model.instructions(member["role"] if member else None)
        result["allowed"] = sorted(work.host.allowed)
        result["extensions"] = {key: model.actions[key] for action, key in extensions.items() if action in result["actions"]}
    return result
