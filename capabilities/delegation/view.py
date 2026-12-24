from collections.abc import Mapping
from dataclasses import dataclass

from ..index import index
from typing import Any

from ...kernel.values import freeze
from .identity import remaining_capacity


@dataclass(frozen=True, slots=True)
class RawReply:
    reply_id: str
    assignment_id: str
    session_id: str
    turn_id: str
    message: str
    inputs: tuple[str, ...]
    source: str
    stage_id: str
    revision: int
    late: bool


@dataclass(frozen=True, slots=True)
class Reply:
    verdict: str
    summary: str
    refs: tuple[str, ...]
    reply_id: str | None = None


@dataclass(frozen=True, slots=True)
class Assignment:
    id: str
    stage_id: str
    parent: str
    role: str
    identity: str
    responsibility: str
    question: str
    constraints: tuple[str, ...]
    inputs: tuple[str, ...]
    supersede: tuple[str, ...]
    writable: bool
    status: str
    session_id: str | None
    thread_id: str | None
    reply: Reply | None
    task_key: str | None
    outputs: tuple[Mapping[str, str], ...]
    verification: str | None


@dataclass(frozen=True, slots=True)
class Delegation:
    outcome: str
    constraints: tuple[str, ...]
    remaining_slots: int | None
    remaining_depth: int | None
    host_features: frozenset[str]
    assignments: Mapping[str, Assignment]
    replies: Mapping[str, RawReply]


def assignment_view(item):
    reply = item.get("reply")
    if reply:
        reply = Reply(reply["verdict"], reply["summary"], tuple(reply["artifacts"]), reply.get("reply_id"))
    return Assignment(
        id=item["assignment_id"], stage_id=item["stage"], parent=item["parent"], role=item["role"],
        identity=item["identity"], responsibility=item["responsibility"], question=item["question"],
        constraints=tuple(item["constraints"]), inputs=tuple(item["inputs"]), supersede=tuple(item["supersede"]),
        writable=bool(item["output_dir"]), status=item["status"], session_id=item.get("session_id"),
        thread_id=item.get("thread_id"), reply=reply,
        task_key=item["task_key"], outputs=freeze(item["outputs"]), verification=item.get("verification"),
    )


def raw_reply(item):
    return RawReply(item["reply_id"], item["assignment_id"], item["session_id"], item["turn_id"],
                    item["message"], tuple(item["inputs"]), item["source"], item["stage"],
                    item["revision"], item["late"])


def project(work):
    state = work.ext("delegation")
    replies = state["replies"] if "replies" in work.uses else {}
    return Delegation(
        state["outcome"], tuple(state["constraints"]), remaining_capacity(work, "remaining_slots"),
        remaining_capacity(work, "remaining_depth"), frozenset(work.host.allowed),
        index(state["assignments"], assignment_view), index(replies, raw_reply),
    )


def related_assignments(work, assignment_id, binding=None):
    assignments = work.ext("delegation")["assignments"]
    item = assignments[assignment_id]
    if binding is None:
        session, thread = item.get("session_id"), item.get("thread_id")
    else:
        if binding.action != "bind" or binding.params["assignment"] != assignment_id:
            raise ValueError("expected a binding for this assignment")
        session, thread = binding.params["session_id"], binding.params.get("thread_id")
    return frozenset(
        key for key, other in assignments.items() if key != assignment_id and (
            (session and other.get("session_id") == session) or (thread and other.get("thread_id") == thread)
        )
    )
