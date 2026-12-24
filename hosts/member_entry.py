"""Format a member invitation and recognize it in a host observation."""

import re
import shlex

from ..capabilities import Runtime
from ..catalog.commands import context_entry

ENTRY = re.compile(r"--work (w-[0-9a-f]{32}) --as ([0-9a-f]{32}) --member-key=")


def entry_text(entry):
    start = shlex.join([*entry, *context_entry(Runtime.action_schemas())])
    return (f"若已收到 Trellis 任务说明，按说明执行。否则先执行 {start} 取得当前指引。"
            "保留完整入口前缀，按返回的动作和参数执行。待绑定时按 retry 重试。")


def entry_targets(message):
    return ENTRY.findall(message)


def member_invocation(command):
    """Parse only an unambiguous invocation of the issued member context entry."""
    if not isinstance(command, str) or len(matches := entry_targets(command)) != 1:
        return None
    try:
        args = shlex.split(command)
    except ValueError:
        return None
    keys = [arg.partition("=")[2] for arg in args if arg.startswith("--member-key=")]
    if len(keys) != 1 or not keys[0].isascii() or "context" not in args:
        return None
    return (*matches[0], keys[0])
