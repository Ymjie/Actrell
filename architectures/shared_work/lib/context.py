"""Actor-scoped task information and available targets."""

from ....kernel.errors import PermissionDenied
from ....kernel.interfaces import available_actions
from ....kernel.identity import remaining_capacity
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
        for item in work.state["assignments"].values()
    )


def main_task(work, result):
    files = work.state
    result.update(workspace=files["workspace"], outcome=work.data["outcome"])
    if "finish" in work.permissions:
        result.update(expected=files["expected"], delivery_dir=files["delivery_dir"])
    result["current"] = dict(files["latest"])


def compact(work, result):
    result["architecture"] = {"id": work.model.name}
    for field in ("required_features", "roles", "constraints",
                  "guidance", "expected", "delivery_dir", "supersede", "task_key"):
        if not result.get(field):
            result.pop(field, None)


def context(work, guidance=None, *, brief=False):
    model, member = work.model, work.assignment
    guidance = dict(guidance or {})
    candidates = guidance.pop("actions", None)
    result = available_actions(work, candidates, brief=brief)
    fields = ("version", "chosen_by", "reason")
    result.update(
        actor={"id": work.actor.id, "identity": work.actor.identity}, guidance=guidance,
        required_features=work.architecture["features"], constraints=work.state["constraints"],
        architecture={"id": model.name, **{key: work.architecture[key] for key in fields}},
    )
    if "delegate" in work.permissions:
        allowed = "delegate" in result["actions"]
        result["roles"] = list(model.roles) if allowed else []
        result["delegation"] = {
            **guidance.get("limits", {}), "allowed": allowed,
            "reason": result["blocked"].get("delegate", guidance.get("wait")),
            "remaining_depth": remaining_capacity(work, "remaining_depth"),
            "remaining_slots": remaining_capacity(work, "remaining_slots"),
        }
    if "evidence" in result["actions"]:
        result["acceptance"] = work.criteria
    if member:
        member_task(work, result)
    else:
        main_task(work, result)
    if brief or member:
        compact(work, result)
    if not brief:
        path = model.roles[member["role"]] if member else "roles/main.md"
        result["instructions"] = (model.root / path).read_text(encoding="utf-8")
        result["allowed"] = sorted(work.host.allowed)
    return result
