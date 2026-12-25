"""Validate the sender against an existing assignment."""

import time
from typing import Any

from ....kernel.errors import InvalidState, PermissionDenied


def check_member(state, member, host_reply_for):
    if member["status"] == "bound":
        return
    # The host can still archive a turn after both ends of a delegation have closed.
    closed = ("returned", "withdrawn")
    if member["status"] not in closed or not isinstance(host_reply_for, str):
        raise InvalidState("unknown or inactive assignment", status=member["status"])
    child = state["assignments"].get(host_reply_for)
    if (not child or child["parent"] != member["assignment_id"] or child["status"] not in closed):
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
        item = data["state"]["assignments"].get(store.actor)
        if not item or item["status"] != "prepared":
            return data
        if data["status"] != "active":
            raise ValueError("assignment no longer active")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return data
        time.sleep(min(remaining, delay))
        delay = min(delay * 2, 1)


def member_snapshot(store, data):
    item = data["state"]["assignments"][store.actor]
    envelope = {"work_id": store.work_id, "revision": data["revision"]}
    if item["status"] == "prepared":
        return {**envelope, "pending": "bind"}
    if item["status"] in ("withdrawn", "returned"):
        return {
            **envelope, "status": item["status"], "stop": True, "actions": [],
            "reason": item.get("reason") or item["reply"]["verdict"],
            "closed_revision": item.get("closed_revision", item.get("returned_revision")),
        }
    return None


def participants(data):
    return data["state"]["assignments"]


def entry(store, data, call):
    if call.action != "context":
        return data, None
    if call.params["wait_bound"]:
        data = wait_bound(store, call.params["wait_bound"])
    return data, member_snapshot(store, data)


def authorize(work, spec, call):
    if call and call.action == "receive":
        item = work.state["assignments"].get(call.params["assignment"])
        if item and item["status"] in ("returned", "withdrawn"):
            return True
    if work.assignment and not spec.recovery:
        for ref in work.artifacts.active_inputs(work.assignment):
            if work.artifacts.stale([ref]):
                raise InvalidState(f"assignment input is stale: {ref}", ref=ref)
    return False


def describe_action(work, name, item, task):
    if work.assignment and name == "status":
        item["params"] = {}
    if work.assignment and name == "publish":
        if "publication" in task:
            item["publication"] = task["publication"]
        item["source_choices"] = task.get("source_choices", [])
    if name == "delegate":
        item["roles"] = task["roles"]
