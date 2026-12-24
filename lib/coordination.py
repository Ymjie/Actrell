"""Validate the sender against an existing assignment."""

import time
from typing import Any

from ..kernel.errors import InvalidState, PermissionDenied
from ..kernel.declarations import DeclarationError


class MemberEnvironment:
    """Use adapter capabilities saved for the stage and current project policy."""

    def __init__(self, project, data, allowed):
        self.project = project
        self.name = data["host"]
        self.recovery_actions = data["recovery_actions"]
        self.supported = set(data["host_features"])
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
    child = data["assignments"].get(host_reply_for)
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


def wait_bound(store, seconds):
    """Return one authenticated snapshot for the waiting, stopped or active task."""
    if not 0 <= seconds <= 3600:
        raise ValueError("binding timeout must be between 0 and 3600 seconds")
    deadline = time.monotonic() + seconds
    delay = 0.25
    while True:
        data = store.read()
        item = data["assignments"].get(store.actor)
        if not item or item["status"] != "prepared":
            return data
        if data["status"] != "active" or item["stage"] != data["current_stage"]:
            raise ValueError("assignment no longer active")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return data
        time.sleep(min(remaining, delay))
        delay = min(delay * 2, 1)


def member_snapshot(store, data):
    item = data["assignments"][store.actor]
    envelope = {"work_id": store.work_id, "revision": data["revision"]}
    if item["status"] == "prepared":
        return {**envelope, "pending": "bind"}
    if item["status"] in ("withdrawn", "returned"):
        return {
            **envelope, "status": item["status"], "stop": True, "actions": [], "stage": item["stage"],
            "reason": item.get("reason") or item["reply"]["verdict"],
            "closed_revision": item.get("closed_revision", item.get("returned_revision")),
            "host_cleanup": item.get("host_cleanup"),
        }
    return None
