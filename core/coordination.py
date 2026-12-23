"""Validate the sender against an existing assignment."""

from typing import Any

from .declarations import CatalogError, names


class MemberEnvironment:
    """Use the goal's recorded capabilities and the member's current report."""

    def __init__(self, project, goal, reported):
        self.project = project
        self.name = goal["host"]
        self.recovery_actions = goal.get("recovery_actions", ())
        self.supported = set(goal["available"])
        self.allowed = self.supported.copy()
        configured = project.hosts.get(self.name, {}).get("available")
        if configured is not None:
            self.allowed.intersection_update(names(configured, "available"))
        if reported is not None:
            self.allowed.intersection_update(reported)
            self.available = self.allowed.copy()
        else:
            self.available = self.allowed & {"offline", "local-files"}

    def require(self, *features, proposal=False):
        missing = set(features) - (self.allowed if proposal else self.available)
        if missing:
            raise CatalogError(f"member capability unavailable or unconfirmed: {sorted(missing)}")

    def identity(self):
        return {}

    def describe(self):
        return {
            "supported": sorted(self.supported),
            "available": sorted(self.available),
            "unconfirmed": sorted(self.allowed - self.available),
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
