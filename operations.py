"""Local operation records, sanitized events and captured subprocess output."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import secrets
import signal
import subprocess
import time
from pathlib import Path
from typing import Any, Iterable

from .event_log import append_event, redact_argv, redact_text, utc_now


NOTE_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|token|access[-_ ]?token|refresh[-_ ]?token|"
    r"cookie|authorization|api[-_ ]?key|secret|session|credential|signature)"
    r"(\s*(?:=|:|is)\s*)([^\s,;]+)"
)


def new_operation_id(capability_id: str) -> str:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{capability_id}-{stamp}-{secrets.token_hex(4)}"


def validate_operation_id(value: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,200}", value):
        raise ValueError("invalid operation ID")
    return value


def normalize_remainder(values: Iterable[str]) -> list[str]:
    items = [str(value) for value in values]
    if items and items[0] == "--":
        return items[1:]
    return items


def redact_note(value: str | None) -> str | None:
    if value is None:
        return None
    redacted = NOTE_SECRET_RE.sub(r"\1\2<redacted>", redact_text(value))
    return redact_text(redacted)


def normalize_declared_artifacts(
    values: Iterable[str], cwd: Path
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for raw in values:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = cwd / path
        result.append({"path": str(path.resolve(strict=False))})
    return result


def describe_artifacts(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    described: list[dict[str, Any]] = []
    for item in items:
        path = Path(item["path"])
        exists = path.exists()
        described.append(
            {
                "path": item["path"],
                "exists": exists,
                "kind": "dir" if exists and path.is_dir() else "file" if exists else None,
                "size_bytes": path.stat().st_size if exists and path.is_file() else None,
            }
        )
    return described


def kill_process_group(process: subprocess.Popen[Any]) -> None:
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return
    else:
        process.kill()


def result_path(run_dir: Path, operation_id: str) -> Path:
    return run_dir / "operations" / f"{operation_id}.json"


def fingerprint(path: Path) -> str:
    if not path.is_file():
        raise ValueError(f"expected a file: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        path.parent.chmod(0o700)
    except OSError:
        pass
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    try:
        temporary.chmod(0o600)
    except OSError:
        pass
    os.replace(temporary, path)


def common_manifest(
    *,
    operation_id: str,
    capability_id: str | None,
    effect: str | None,
    command: list[str],
    cwd: Path,
    started_at: str,
    finished_at: str,
    duration_ms: int,
    status: str,
    exit_code: int,
    timeout_seconds: float | None,
    note: str | None,
    artifacts: list[dict[str, Any]],
) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "operation_id": operation_id,
        "capability_id": capability_id,
        "effect": effect,
        "status": status,
        "argv": redact_argv(command),
        "cwd": str(cwd),
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_ms": duration_ms,
        "exit_code": exit_code,
        "timeout_seconds": timeout_seconds,
        "artifacts": describe_artifacts(artifacts),
        "note": redact_note(note),
    }
    return manifest


def append_operation_event(
    run_dir: Path,
    *,
    tool: str,
    command: list[str],
    cwd: Path,
    started_at: str,
    finished_at: str,
    duration_ms: int,
    exit_code: int,
    status: str,
    error: str | None,
    note: str | None,
) -> None:
    event_status = "success" if status == "success" else "error"
    event_note = note
    if status not in {"success", "error"}:
        event_note = f"operation_status={status}" + (f"; {note}" if note else "")
    append_event(
        run_dir / "events.jsonl",
        tool=tool,
        argv=command,
        cwd=str(cwd),
        started_at=started_at,
        finished_at=finished_at,
        duration_ms=duration_ms,
        exit_code=exit_code,
        status=event_status,
        error=error,
        note=event_note,
    )


def record_operation(
    *,
    command: list[str],
    environment: dict[str, str],
    capability: dict[str, Any],
    run_dir: Path,
    cwd: Path,
    timeout_seconds: float | None,
    note: str | None,
    artifact_values: Iterable[str],
    module: str | None = None,
    task: str | None = None,
    application: str = "trellis",
    architecture: str | None = None,
    operation_id: str | None = None,
    binding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    operation_id = validate_operation_id(operation_id or new_operation_id(capability["id"]))
    operation_dir = run_dir / "operations" / operation_id
    operation_dir.mkdir(parents=True, exist_ok=binding is None, mode=0o700)
    try:
        operation_dir.chmod(0o700)
    except OSError:
        pass
    stdout_path = operation_dir / "stdout.log"
    stderr_path = operation_dir / "stderr.log"
    artifacts = normalize_declared_artifacts(artifact_values, cwd)
    effective_timeout = (
        float(timeout_seconds)
        if timeout_seconds is not None
        else float(capability["default_timeout_seconds"])
    )
    started_at = utc_now()
    started = time.monotonic()
    error: str | None = None
    status = "error"
    exit_code = 127
    process: subprocess.Popen[Any] | None = None
    with stdout_path.open("wb") as stdout_handle, stderr_path.open("wb") as stderr_handle:
        try:
            process = subprocess.Popen(
                command,
                cwd=str(cwd),
                env=environment,
                stdout=stdout_handle,
                stderr=stderr_handle,
                start_new_session=os.name == "posix",
            )
            try:
                exit_code = process.wait(timeout=effective_timeout)
                status = "success" if exit_code == 0 else "error"
                if exit_code != 0:
                    error = f"command exited with status {exit_code}"
            except subprocess.TimeoutExpired:
                kill_process_group(process)
                process.wait()
                exit_code = 124
                status = "timeout"
                error = f"command exceeded timeout of {effective_timeout:g} seconds"
        except OSError as exc:
            exit_code = 127
            status = "error"
            error = str(exc)
            stderr_handle.write((error + "\n").encode("utf-8"))
    for log_path in (stdout_path, stderr_path):
        try:
            log_path.chmod(0o600)
        except OSError:
            pass
    duration_ms = max(0, round((time.monotonic() - started) * 1000))
    finished_at = utc_now()
    manifest = common_manifest(
        operation_id=operation_id,
        capability_id=capability["id"],
        effect=capability["effect"],
        command=command,
        cwd=cwd,
        started_at=started_at,
        finished_at=finished_at,
        duration_ms=duration_ms,
        status=status,
        exit_code=exit_code,
        timeout_seconds=effective_timeout,
        note=note,
        artifacts=artifacts,
    )
    if module is not None:
        manifest.update(application=application, architecture=architecture, module=module, task=task)
    if binding:
        manifest["binding"] = binding
        if status == "success":
            try:
                manifest["outputs"] = {key: fingerprint(Path(path)) for key, path in binding["output"].items()}
            except (OSError, ValueError) as exc:
                status, exit_code, error = "error", 1, str(exc)
                manifest.update(status=status, exit_code=exit_code)
    manifest["stdout_path"] = str(stdout_path)
    manifest["stderr_path"] = str(stderr_path)
    manifest["streamed"] = False
    manifest["error"] = redact_text(error) if error else None
    record_path = result_path(run_dir, operation_id)
    manifest["operation_path"] = str(record_path)
    write_json(record_path, manifest)
    tool_id = ":".join(part for part in (application, module, task, capability["id"]) if part)
    append_operation_event(
        run_dir,
        tool=tool_id,
        command=command,
        cwd=cwd,
        started_at=started_at,
        finished_at=finished_at,
        duration_ms=duration_ms,
        exit_code=exit_code,
        status=status,
        error=error,
        note=f"operation={operation_id}; record={record_path}",
    )
    return manifest
