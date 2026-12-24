"""Native tool calls for the Codex collaboration interface."""

from __future__ import annotations

from typing import Any

TRELLIS_API = 4
ENTRY_FORMAT = "text"
RECOVERY_ACTIONS = ("list", "wait", "interrupt")


def native_sync(action: str, objective: str | None) -> dict:
    if action == "get":
        return {"tool": "goals__get_goal", "arguments": {}, "execution": "proposal"}
    if action == "create" and objective:
        return {"tool": "goals__create_goal", "arguments": {"objective": objective}, "execution": "proposal"}
    if action == "complete":
        return {"tool": "goals__update_goal", "arguments": {"status": "complete"}, "execution": "proposal"}
    raise ValueError("invalid native sync action")


def call(tool: str, **arguments) -> dict[str, Any]:
    return {"tool": f"functions.collaboration__{tool}", "arguments": arguments, "execution": "proposal"}


def identity(env):
    return {"thread_id": env.get("CODEX_THREAD_ID"), "source": "environment"}


def spawn(request: dict[str, Any]) -> dict[str, Any]:
    name = request["role"].replace("-", "_") + "_" + request["assignment_id"]
    message = f"[trellis:{request['work_id']}:{request['assignment_id']}] {request['entry']}"
    proposal = call("spawn_agent", task_name=name, message=message, fork_turns="none")
    proposal["instruction"] = "按授权用 Codex 原生工具执行 call.tool，原样传入 call.arguments。以真实返回值核对会话。"
    return proposal


def control(session_id: str, action: str, *, message: str | None = None, timeout_ms: int | None = None) -> dict:
    if action != "wait" and timeout_ms is not None:
        raise ValueError("only wait accepts a timeout")
    if action in ("message", "followup"):
        if not message or not message.strip():
            raise ValueError(f"{action} requires a message")
        tool = "send_message" if action == "message" else "followup_task"
        return call(tool, target=session_id, message=message)
    if message is not None:
        raise ValueError(f"{action} does not accept a message")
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
