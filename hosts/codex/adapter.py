"""Native tool calls for the Codex collaboration interface."""
from __future__ import annotations

import json
import shlex
from typing import Any


TRELLIS_API = 1


def native_goal(action: str, objective: str | None) -> dict:
    if action == "get":
        return {"tool": "goals__get_goal", "arguments": {}, "execution": "proposal"}
    if action == "create" and objective:
        return {"tool": "goals__create_goal", "arguments": {"objective": objective}, "execution": "proposal"}
    if action == "complete":
        return {"tool": "goals__update_goal", "arguments": {"status": "complete"}, "execution": "proposal"}
    raise ValueError("invalid native goal action")


def call(tool: str, **arguments) -> dict[str, Any]:
    return {"tool": f"functions.collaboration__{tool}", "arguments": arguments, "execution": "proposal"}


def spawn(request: dict[str, Any]) -> dict[str, Any]:
    role = request["role"]
    task_name = f"{role.replace('-', '_')}_{request['assignment_id'][:12]}"
    fields = ("assignment_id", "question", "inputs", "constraints", "output_dir", "coordination")
    brief = json.dumps({key: request[key] for key in fields}, ensure_ascii=False)
    if "goal_id" in request:
        prefix = shlex.join([*request["entry"], "--goal", request["goal_id"], "--as", request["assignment_id"]])
        message = (
            f"项目业务只通过 {prefix} 交互。先运行该命令加 context 取得职责、当前输入与验收依据。"
            "如会话尚未绑定，请等主会话确认后再执行。保留 --goal 和 --as。仅使用委派范围内的材料，"
            "没有 output_dir 时只读。只用公开材料和分配的输入，禁止查找应用源码、脚本或母版。"
            "回答问题并给出判断依据、限制和实际产物。\n"
            f"委派数据 {brief}"
        )
        return call("spawn_agent", task_name=task_name, message=message, fork_turns="none")
    message = (
        f"通过 bin/trellis --host codex context {request['task_id']} --role {role} 取得本次任务与角色说明。"
        "项目业务仅通过 Trellis 访问。按需使用 read、export、list、run 或 command。"
        "回答委派问题，说明依据、限制和实际产物。output_dir 为空时只读。\n"
        f"委派数据 {brief}"
    )
    return call("spawn_agent", task_name=task_name, message=message, fork_turns="none")


def control(session_id: str, action: str, *, message: str | None = None, timeout_ms: int | None = None) -> dict:
    if action != "wait" and timeout_ms is not None:
        raise ValueError("only wait accepts --timeout-ms")
    if action in ("message", "followup"):
        if not message or not message.strip():
            raise ValueError(f"{action} requires --message")
        tool = "send_message" if action == "message" else "followup_task"
        return call(tool, target=session_id, message=message)
    if message is not None:
        raise ValueError(f"{action} does not accept --message")
    if action == "interrupt":
        return call("interrupt_agent", target=session_id)
    if action == "list":
        return call("list_agents")
    if action == "wait":
        # Codex wakes on any mailbox update. The event's sender identifies the session.
        if timeout_ms is None:
            return call("wait_agent")
        if not 10_000 <= timeout_ms <= 3_600_000:
            raise ValueError("wait timeout must be 10000–3600000 ms")
        return call("wait_agent", timeout_ms=timeout_ms)
    raise ValueError(f"unknown Codex session action: {action}")
