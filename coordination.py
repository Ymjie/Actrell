"""A JSON boundary between a host's own session manager and its chosen roles."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable
from uuid import uuid4

from .architecture import Application
from .registry import Module


IDENTITY = ("assignment_id", "application", "architecture", "module", "task", "role", "question")


def assignment(
    module: Module, task: str, role: str, question: str, *,
    inputs: Iterable[Path] = (), output_dir: Path | None = None,
    constraints: Iterable[str] = (), exclude_sessions: Iterable[str] = (),
) -> dict[str, Any]:
    """Prepare a host request without starting sessions or creating directories."""
    if not question.strip():
        raise ValueError("an assignment needs a question")
    request = {
        **module.context(task, role),
        "assignment_id": uuid4().hex,
        "question": question,
        "inputs": [str(path.expanduser().resolve(strict=True)) for path in inputs],
        "output_dir": str(output_dir.expanduser().resolve()) if output_dir else None,
        "constraints": list(constraints),
        "exclude_sessions": [value.strip() for value in exclude_sessions],
    }
    request["coordination"] = module.architecture.driver.prepare(request.copy())
    return request


def validate_assignment(application: Application, request: dict[str, Any]) -> None:
    if not isinstance(request, dict) or type(request.get("schema_version")) is not int or request["schema_version"] != 1:
        raise ValueError("expected a Trellis assignment")
    if request.get("application") != application.name or request.get("architecture") != application.architecture.name:
        raise ValueError("assignment belongs to a different application or architecture")
    if any(not isinstance(request.get(key), str) or not request[key].strip() for key in IDENTITY):
        raise ValueError("missing assignment fields")
    excluded = request.get("exclude_sessions")
    if not isinstance(excluded, list) or not all(isinstance(value, str) for value in excluded):
        raise ValueError("missing session exclusions")


def check_session(request: dict[str, Any], session_id: str) -> str:
    if not isinstance(session_id, str) or not session_id.strip() or session_id.strip() in request["exclude_sessions"]:
        raise ValueError("missing or excluded host session")
    session_id = session_id.strip()
    if "session_id" in request and request["session_id"] != session_id:
        raise ValueError("session does not match the bound assignment")
    return session_id


def accept_handoff(
    application: Application, request: dict[str, Any], session_id: str, *,
    summary: str, artifacts: Iterable[Path] = (),
) -> dict[str, Any]:
    """The host supplies the actual session ID. Business acceptance remains separate."""
    validate_assignment(application, request)
    if "host" in request and "session_id" not in request:
        raise ValueError("bind the actual host session before handoff")
    session_id = check_session(request, session_id)
    if not summary.strip():
        raise ValueError("a handoff needs an actual result or a reason for blocking")
    paths = []
    for artifact in artifacts:
        if not isinstance(request.get("output_dir"), str) or not request["output_dir"]:
            raise ValueError("read-only assignment cannot publish artifacts")
        root = Path(request["output_dir"])
        path = (root / artifact).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"missing or out-of-scope artifact: {artifact}")
        paths.append(str(path))
    reply = {
        **{key: request[key] for key in IDENTITY},
        "session_id": session_id,
        "summary": summary,
        "artifacts": paths,
    }
    if "host" in request:
        reply["host"] = request["host"]
    application.architecture.driver.validate(request, reply)
    return reply
