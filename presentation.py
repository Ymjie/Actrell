"""Command-line entry points and hints shared with native session launchers."""

import os
import re
import shlex
import sys
from pathlib import Path

from .capabilities import Runtime, context_changes

PACKAGE = Path(__file__).resolve().parent
ENTRY = re.compile(r"--work (w-[0-9a-f]{32}) --as ([0-9a-f]{32}) --member-key=")
RESERVED = {"request-id", "check", "stage", "help", "batch"}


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


def field_option(key, field):
    name = field.get("item_name", key).replace("_", "-")
    return "--param." + name if name in RESERVED else "--" + name


def command(action, params, *, request_id=None):
    spec = Runtime.action_schemas()[action]
    args = action.split(":")
    if request_id is not None:
        return [*args, "--batch", "-", "--request-id", request_id]
    for key, field in spec["params"].items():
        if key not in params:
            continue
        values = params[key] if field["repeat"] else [params[key]]
        for value in values:
            if not field.get("positional"):
                args.append(field_option(key, field))
            args.append(str(value))
    return args


def render_context(result):
    if result.get("missing"):
        schemas = Runtime.action_schemas()
        for name, fields in result["missing"].items():
            params = schemas.get(name, {}).get("params", {})
            fields[:] = [params.get(key, {}).get("item_name", key) for key in fields]
    if result.get("pending"):
        result["retry"] = shlex.join(command("context", {"wait_bound": 15}))
    if publication := result.get("publication"):
        result["publish_commands"] = [command("publish", publication["rows"][0], request_id=publication.get("request_id"))]
    return result


def member_entry(result, project, adapter):
    record = result["assignment"]
    key = record["assignment_id"]
    entry = [
        os.environ.get("TRELLIS_PYTHON") or sys.executable, "-IBS", str(PACKAGE),
        "--project", str(project), "--work", result["work_id"], "--as", key, "--member-key=" + result.pop("member_key"),
    ]
    result["member_entry"] = entry
    if adapter is None or result.get("reused"):
        return
    if adapter.entry_format == "text":
        start = shlex.join([*entry, *command("context", {"wait_bound": 15})])
        entry = (f"若已收到 Trellis 任务说明，按说明执行。否则先执行 {start} 取得当前指引。"
                 "保留完整入口前缀，按返回的动作和参数执行。待绑定时按 retry 重试。")
    result["call"] = adapter.spawn({
        "role": record["role"], "project": str(project), "assignment_id": key,
        "work_id": result["work_id"], "entry": entry,
    })


def present_result(result, project, adapter, *, previous=None, brief=False):
    if "member_key" in result:
        member_entry(result, project, adapter)
    if adapter is not None and "operation" in result:
        result["call"] = adapter.proposal(result.pop("operation"))
    return context_changes(previous, render_context(result), brief=brief)
