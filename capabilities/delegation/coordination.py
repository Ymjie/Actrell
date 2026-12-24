"""Validate the sender against an existing assignment."""

from typing import Any

from ...kernel.errors import InvalidState, PermissionDenied
from ...kernel.declarations import DeclarationError


class MemberEnvironment:
    """Use adapter capabilities saved for the stage and current project policy."""

    def __init__(self, project, data, allowed):
        self.project = project
        self.name = data["host"]
        self.recovery_actions = data["extensions"]["delegation"]["recovery_actions"]
        self.supported = set(data["extensions"]["delegation"]["host_features"])
        self.allowed = self.supported.intersection(allowed)

    def require(self, *features):
        missing = set(features) - self.allowed
        if missing:
            raise DeclarationError(f"member host features unavailable: {sorted(missing)}")

    def identity(self):
        return {}


def check_member(data, member, host_reply_for):
    if member["status"] == "bound":
        if member["stage"] != data["current_stage"]:
            raise InvalidState("inactive stage", stage=member["stage"])
        return
    # The host can still archive a turn after both ends of a delegation have closed.
    closed = ("returned", "withdrawn")
    if member["status"] not in closed or not isinstance(host_reply_for, str):
        raise InvalidState("unknown or inactive assignment", status=member["status"])
    child = data["extensions"]["delegation"]["assignments"].get(host_reply_for)
    if (not child or child["parent"] != member["assignment_id"] or child["status"] not in closed
            or child["instance_id"] != member["instance_id"]):
        raise PermissionDenied("late observations require a closed direct child in the original instance")


def check_session(request: dict[str, Any], session_id: str) -> str:
    if (
        not isinstance(session_id, str)
        or not session_id.strip()
        or session_id.strip() in request["exclude_sessions"]
    ):
        raise PermissionDenied("missing or excluded host session")
    session_id = session_id.strip()
    if "session_id" in request and request["session_id"] != session_id:
        raise PermissionDenied("session does not match the bound assignment")
    return session_id
