"""Eligible assignments for each team interface."""

from . import replies


def assignments(work, *statuses, direct=False, leaf=False):
    items = work.state["assignments"]
    parents = set()
    if leaf:
        parents = {item["parent"] for item in items.values() if item["status"] in ("prepared", "bound")}
    for key, item in items.items():
        if item["status"] not in statuses or key in parents:
            continue
        if (direct or work.assignment) and item["parent"] != work.actor.id:
            continue
        yield key, item


def bind_targets(work):
    return {key: "thread_id" if item.get("launch", {}).get("thread_id") else None
            for key, item in assignments(work, "prepared")}


def handoff_targets(work):
    received = replies.received_assignments(work)
    return {key: "reply_id" if key in received else "summary"
            for key, _ in assignments(work, "bound", direct=True, leaf=True)}


def withdraw_targets(work):
    return {key: "session_id" if item["status"] == "bound" else None
            for key, item in assignments(work, "bound", "prepared", leaf=True)}


def receive_targets(work):
    return {key: None for key, _ in assignments(work, "bound", direct=True)}


def session_targets(work):
    return {key: None for key, _ in assignments(work, "bound")}
