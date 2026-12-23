#!/usr/bin/env python3
"""Append sanitized tool events to a run-local events.jsonl file.

The logger has two modes:

  event_log.py run --file RUN/events.jsonl --tool NAME -- COMMAND ...
  event_log.py append --file RUN/events.jsonl --tool NAME --status blocked ...

`run` executes the command with inherited stdio, measures its duration, records
its exit code, and redacts credential-like arguments before writing. `append`
records a tool or subagent decision that was not itself a subprocess.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


SENSITIVE_KEY_RE = re.compile(
    r"(?i)^(?:password|passwd|pwd|token|access[-_]?token|refresh[-_]?token|"
    r"id[-_]?token|cookie|authorization|auth|api[-_]?key|apikey|secret|"
    r"client[-_]?secret|session|sessionid|credential|sign|signature)$"
)
BEARER_RE = re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/=-]+")
QUERY_SECRET_RE = re.compile(
    r"(?i)((?:password|passwd|pwd|token|access_token|refresh_token|cookie|"
    r"authorization|api_key|apikey|secret|session|sessionid|sign|signature)=)"
    r"[^&\s#]+"
)
HEADER_SECRET_RE = re.compile(
    r"(?i)^\s*(authorization|cookie|set-cookie|x-api-key|api-key|x-auth-token|"
    r"proxy-authorization)\s*:\s*(.+)$"
)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )


def _sensitive_key(name: str) -> bool:
    normalized = name.strip().lstrip("-").split("=", 1)[0]
    normalized = normalized.replace("-", "_")
    return bool(SENSITIVE_KEY_RE.fullmatch(normalized))


def _redact_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
    except ValueError:
        return value
    if not parsed.scheme or not parsed.netloc:
        return value
    changed = False
    query: list[tuple[str, str]] = []
    for key, item in parse_qsl(parsed.query, keep_blank_values=True):
        if _sensitive_key(key):
            query.append((key, "<redacted>"))
            changed = True
        else:
            query.append((key, item))
    if not changed:
        return value
    return urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment)
    )


def redact_text(value: str) -> str:
    """Redact credential-like text embedded in an argument or error message."""
    text = BEARER_RE.sub(r"\1<redacted>", value)
    text = QUERY_SECRET_RE.sub(r"\1<redacted>", text)
    header = HEADER_SECRET_RE.match(text)
    if header:
        return f"{header.group(1)}: <redacted>"
    if "://" in text and not any(ch.isspace() for ch in text):
        return _redact_url(text)
    return text


def redact_argv(argv: Iterable[str]) -> list[str]:
    redacted: list[str] = []
    redact_next = False
    for raw in argv:
        arg = str(raw)
        if redact_next:
            redacted.append("<redacted>")
            redact_next = False
            continue
        if arg.startswith("-") and "=" in arg:
            name, value = arg.split("=", 1)
            redacted.append(
                f"{name}=<redacted>" if _sensitive_key(name) else f"{name}={redact_text(value)}"
            )
            continue
        if arg.startswith("-") and _sensitive_key(arg):
            redacted.append(arg)
            redact_next = True
            continue
        redacted.append(redact_text(arg))
    if redact_next:
        redacted.append("<redacted>")
    return redacted


def _append_locked(path: Path, event: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(f".{path.name}.lock")
    line = json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n"
    with lock_path.open("a", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        try:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line)
                handle.flush()
                os.fsync(handle.fileno())
        finally:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)


def append_event(
    path: Path,
    *,
    tool: str,
    argv: Iterable[str] = (),
    cwd: str | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
    duration_ms: int | None = None,
    exit_code: int | None = None,
    status: str = "info",
    error: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    finished = finished_at or utc_now()
    event: dict[str, Any] = {
        "schema_version": 1,
        "event_id": str(uuid.uuid4()),
        "run_id": path.parent.name,
        "tool": tool,
        "argv": redact_argv(argv),
        "cwd": cwd or os.getcwd(),
        "started_at": started_at or finished,
        "finished_at": finished,
        "duration_ms": duration_ms,
        "exit_code": exit_code,
        "status": status,
        "error": redact_text(error) if error else None,
    }
    if note:
        event["note"] = redact_text(note)
    _append_locked(path, event)
    return event


def run_and_log(
    path: Path,
    command: list[str],
    *,
    tool: str | None = None,
    cwd: str | None = None,
    note: str | None = None,
) -> int:
    if not command:
        raise ValueError("a command is required after --")
    if command[0] == "--":
        command = command[1:]
    started_at = utc_now()
    started = time.monotonic()
    exit_code: int | None
    error: str | None = None
    try:
        completed = subprocess.run(command, cwd=cwd, check=False)
        exit_code = completed.returncode
        status = "success" if exit_code == 0 else "error"
        if exit_code != 0:
            error = f"command exited with status {exit_code}"
            if exit_code < 0:
                exit_code = 128 + abs(exit_code)
    except OSError as exc:
        exit_code = 127
        status = "error"
        error = str(exc)
    duration_ms = max(0, round((time.monotonic() - started) * 1000))
    append_event(
        path,
        tool=tool or Path(command[0]).name,
        argv=command,
        cwd=cwd,
        started_at=started_at,
        finished_at=utc_now(),
        duration_ms=duration_ms,
        exit_code=exit_code,
        status=status,
        error=error,
        note=note,
    )
    return exit_code if exit_code is not None else 1


def _run_command(args: argparse.Namespace) -> int:
    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    return run_and_log(
        Path(args.file).expanduser(),
        command,
        tool=args.tool,
        cwd=args.cwd,
        note=args.note,
    )


def _append_command(args: argparse.Namespace) -> int:
    append_event(
        Path(args.file).expanduser(),
        tool=args.tool,
        argv=args.arg or [],
        cwd=args.cwd,
        duration_ms=args.duration_ms,
        exit_code=args.exit_code,
        status=args.status,
        error=args.error,
        note=args.note,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Append sanitized tool events to a run-local events.jsonl"
    )
    subparsers = parser.add_subparsers(dest="mode", required=True)

    run_parser = subparsers.add_parser("run", help="execute and log a command")
    run_parser.add_argument("--file", required=True, help="events.jsonl path")
    run_parser.add_argument("--tool", help="logical tool name, defaults to executable")
    run_parser.add_argument("--cwd", help="working directory for the command")
    run_parser.add_argument("--note", help="optional sanitized note")
    run_parser.add_argument("command", nargs=argparse.REMAINDER)
    run_parser.set_defaults(handler=_run_command)

    append_parser = subparsers.add_parser(
        "append", help="append a manually classified event"
    )
    append_parser.add_argument("--file", required=True, help="events.jsonl path")
    append_parser.add_argument("--tool", required=True, help="logical tool or role name")
    append_parser.add_argument(
        "--status",
        default="info",
        choices=("success", "error", "blocked", "skipped", "info"),
    )
    append_parser.add_argument("--exit-code", type=int)
    append_parser.add_argument("--duration-ms", type=int)
    append_parser.add_argument("--arg", action="append", default=[])
    append_parser.add_argument("--cwd")
    append_parser.add_argument("--error")
    append_parser.add_argument("--note")
    append_parser.set_defaults(handler=_append_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (OSError, ValueError) as exc:
        print(f"event_log: error: {redact_text(str(exc))}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
