"""Validate the sender against an existing assignment."""

from typing import Any

from .declarations import CatalogError, names


class MemberEnvironment:
    """Use adapter capabilities saved for the stage and current project policy."""

    def __init__(self, project, goal):
        self.project = project
        self.name = goal["host"]
        self.recovery_actions = goal.get("recovery_actions", ())
        self.supported = set(goal["host_features"])
        self.allowed = self.supported.copy()
        configured = project.hosts.get(self.name, {}).get("available")
        if configured is not None:
            self.allowed.intersection_update(names(configured, "available"))

    def require(self, *features):
        missing = set(features) - self.allowed
        if missing:
            raise CatalogError(f"member host features unavailable: {sorted(missing)}")

    def identity(self):
        return {}

    def describe(self):
        return {
            "supported": sorted(self.supported),
            "allowed": sorted(self.allowed),
        }


def check_session(request: dict[str, Any], session_id: str) -> str:
    if (
        not isinstance(session_id, str)
        or not session_id.strip()
        or session_id.strip() in request["exclude_sessions"]
    ):
        raise ValueError("missing or excluded host session")
    session_id = session_id.strip()
    if "session_id" in request and request["session_id"] != session_id:
        raise ValueError("session does not match the bound assignment")
    return session_id
