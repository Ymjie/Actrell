"""Action eligibility and host-independent, actor-scoped task information."""

from .declarations import names
from .policy import invoke

PARAMETERS = {
    "add-input": ["name", "path", "format"], "publish": ["name", "path", "format"],
    "evidence": ["basis"], "delegate": ["role", "responsibility", "question"],
    "bind": ["assignment", "session_id"], "handoff": ["assignment", "session_id", "summary"],
    "withdraw": ["assignment", "reason"], "session": ["assignment", "action"],
    "block": ["reason"], "cancel": ["reason"], "decide": ["reason"], "resume": [],
    "finish": [], "transition": ["architecture", "name", "reason"], "deliver": ["ref", "request_id"],
    "native:bind": ["id"], "native:create": [], "native:complete": ["id"], "native:get": [],
}
PERMISSIONS = set(PARAMETERS) | {"grant-inputs", "close-assignment", "use-child-outputs"}
MAIN_ONLY = {"add-input", "finish", "transition", "deliver", "resume", "block", "cancel", "decide"}
RECOVERY = {"session", "withdraw", "handoff", "resume", "cancel", "close-assignment"}


def authorize(work, action, *, read_only=False, cleanup=False):
    if action not in work.permissions:
        raise ValueError(f"{work.architecture.name}: {work.actor['identity']} cannot {action}")
    if work.assignment and (action in MAIN_ONLY or action.startswith("native:")):
        raise ValueError("main session required")
    if action in ("add-input", "publish", "deliver"):
        work.host.require("local-files")
    if action == "session":
        work.host.require("control")
    if action.startswith("native:"):
        work.host.require("native-sync")
    if read_only or cleanup or action in ("native:get", "resume"):
        return
    status = work.data["status"]
    if action == "native:complete":
        if status != "complete" or not work.data["native"]:
            raise ValueError("finish the work item and verify its native ID before syncing")
        return
    if status in ("complete", "cancelled") or (status != "active" and action not in RECOVERY):
        raise ValueError(f"work item is {status}")
    if action == "native:create" and work.data["native"]:
        raise ValueError("native ID already bound")
    if action == "deliver" and not work.data["delivery_dir"]:
        raise ValueError("missing delivery directory")
    if action in ("delegate", "bind", "grant-inputs"):
        work.host.require("delegation")
    if action == "delegate":
        if not work.architecture.roles:
            raise ValueError("no delegatable roles")
        for field in ("remaining_slots", "remaining_depth"):
            if work.remaining_capacity(field) == 0:
                raise ValueError(f"host reports zero {field}")
    if work.assignment:
        if action == "publish" and not work.assignment["output_dir"]:
            raise ValueError("read-only assignment")
        if action not in RECOVERY:
            for ref in work.artifacts.active_inputs(work.assignment):
                if work.artifacts.stale([ref]):
                    raise ValueError(f"assignment input is stale: {ref}")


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
        if actor != item["parent"] and (work.assignment or action == "handoff"):
            continue
        if action in ("withdraw", "handoff") and key in parents:
            continue
        if item["status"] == "prepared" and action in ("withdraw", "bind"):
            yield key
        if item["status"] == "bound" and action in ("session", "withdraw", "handoff"):
            yield key


def context(work, *, brief=False):
    data, model, member = work.data, work.architecture, work.assignment
    guidance = invoke(work, "guidance") or {}
    candidates = names(guidance.pop("actions", work.permissions), "guidance actions")
    limits = guidance.pop("limits", {})
    if guidance.keys() - {"steps", "wait", "reply", "role_constraints"} or not isinstance(limits, dict):
        raise ValueError("invalid guidance")
    actions, blocked, missing, available_targets = [], {}, {}, {}
    parents = None
    for action in work.permissions:
        extension = action.startswith("coord:")
        if action not in PARAMETERS and not extension:
            continue
        if action not in candidates:
            continue
        declaration = model.actions[action.partition(":")[2]] if extension else {}
        try:
            authorize(work, action, read_only=declaration.get("mode") == "read")
            if action in ("session", "withdraw", "handoff", "bind"):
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
        required = [key for key, spec in declaration.get("params", {}).items() if spec.get("required")]
        if not extension:
            required = list(PARAMETERS[action])
        if action == "publish" and member:
            if member["outputs"]:
                required.clear()
            if len(set(member["inputs"]) - set(member["supersede"])) > 1:
                required.append("source")
        if action == "evidence":
            required.append("criterion" if work.criteria else "ref")
        if required and (not brief or extension or member):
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
        "architecture": {k: work.stage[k] for k in ("version", "chosen_by", "instance_id", "reason")},
        "roles": list(model.roles) if delegation["allowed"] else [], "delegation": delegation,
        "constraints": data["constraints"], "guidance": guidance,
    }
    if available_targets:
        result["targets"] = available_targets
    result["architecture"]["id"] = model.name
    if member:
        fields = ("role", "responsibility", "question", "constraints", "inputs", "output_dir", "supersede",
                  "task_key", "outputs")
        result.update({key: member[key] for key in fields})
        if "evidence" in actions:
            result["acceptance"] = work.criteria
        result["stale"] = work.artifacts.stale(work.artifacts.active_inputs(member))
        result["produced"] = {
            key: item["path"] for key, item in work.artifacts.items.items()
            if key not in member["inputs"] and work.artifacts.visible(item)
        }
    else:
        result.update(
            workspace=data["workspace"], expected=data["expected"], delivery_dir=data["delivery_dir"],
            acceptance=work.criteria, outcome=data["outcome"],
            current={key: ref for key, ref in data["latest"].items() if work.artifacts.in_stage(data["artifacts"][ref])},
        )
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
