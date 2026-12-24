"""Native tool calls for the Codex collaboration interface."""

from __future__ import annotations

import shlex
from typing import Any

TRELLIS_API = 4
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
    prefix = shlex.join(request["entry"])
    message = (
        f"[trellis:{request['work_id']}:{request['assignment_id']}] "
        f"若已收到 Trellis 任务说明，直接按说明执行。否则先执行 {prefix} context --wait-bound 15 取得任务。"
        "待绑定时重试，保留完整前缀。根据 context 返回的职责和动作核对宿主实际授权。"
        "只读任务直接回复结论和依据。有文件约定时按需创建输出目录，写入并回读。"
        "将 publish_commands 的参数接在完整前缀后执行。多文件将 publication.rows 的 JSON 数组送入标准输入。"
        "有 source_choices 时按实际来源补齐 --source 或每行的 sources。"
        "回复实际发布的版本和核对结果。"
    )
    return call("spawn_agent", task_name=name, message=message, fork_turns="none")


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
