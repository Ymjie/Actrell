"""Next steps for the direct parent in a team workflow."""

from ...lib import facts
from ...lib.context import context as task_context


def next_step(work, task, delegate_instruction):
    pending = {
        key: item for key, item in work.data["assignments"].items()
        if item["instance_id"] == work.stage["instance_id"] and item["parent"] == work.actor.id
        and item["status"] in ("prepared", "bound")
    }
    progress = facts.assignment_progress(work, pending) if pending else {}
    for key, info in progress.items():
        state = info["progress"]
        if state == "prepared" and "bind" in task["actions"]:
            return {
                "action": "spawn", "assignment": key, "required": True,
                "instruction": "委派已登记。按授权启动对应成员，核对实际会话和绑定。",
            }
        if state == "awaiting-handoff" and key in task.get("targets", {}).get("handoff", ()):
            return {
                "action": "handoff", "assignment": key, "required": True,
                "params": {"assignment": key, "session_id": pending[key]["session_id"]},
                "instruction": "核对团队记录中的原话和成果，再选择回复、交接结论和采纳的版本。",
            }

    if (work.actor.primary and "delegation" in work.stage["features"] and "delegate" in task["actions"]
            and not any(item["identity"] == "member" for item in pending.values())
            and not facts.accepted_members(work)):
        return {"action": "delegate", "params": {"role": "member"}, "required": True, "instruction": delegate_instruction}

    for key, info in progress.items():
        state = info["progress"]
        if state in ("awaiting-creation-receipt", "awaiting-thread", "created"):
            return {
                "action": "team", "assignment": key, "required": False,
                "instruction": "已记录创建调用。核对实际创建结果和线程，确认后绑定，避免重复启动。",
            }
        if state == "replied":
            return {
                "action": "team", "assignment": key, "required": False,
                "params": {"brief": False},
                "instruction": "查看回复和缺少的成果，联系原会话补齐。",
            }
    if pending:
        return {"action": "team", "required": False, "instruction": "查看在途委派，等待真实回复后核对并交接。"}


def team_context(work, guide, delegate_instruction, *, brief):
    task = task_context(work, guide, brief=brief)
    if work.data["status"] == "active" and "bind" in work.permissions:
        step = next_step(work, task, delegate_instruction)
        if step:
            task["guidance"]["next"] = step
    return task
