"""Original messages belong to a bound assignment and a single host turn."""

from .coordination import check_session
from .state import nonempty, signature


def record(work, assignment, session_id, turn_id, message, source):
    if not assignment.get("bound_revision"):
        raise ValueError("receive requires a previously bound session")
    session_id = check_session(assignment, session_id)
    turn_id = nonempty(turn_id)
    nonempty(message)  # Keep the original text, including whitespace and line breaks.
    key = assignment["assignment_id"]
    reply_id = "reply-" + signature([key, session_id, turn_id])
    replies = work.data.setdefault("replies", {})
    if reply_id in replies:
        existing = replies[reply_id]
        if existing["message"] != message:
            raise ValueError("conflicting message for this assignment and turn")
        return existing, True

    late = assignment["status"] != "bound"
    item = {
        "reply_id": reply_id, "assignment_id": key, "session_id": session_id, "turn_id": turn_id,
        "message": message, "source": source, "stage": assignment["stage"], "late": late,
        "inputs": list(work.artifacts.active_inputs(assignment)), "revision": work.base_revision + 1,
    }
    replies[reply_id] = item
    work.changed("late-reply" if late else "reply-received", id=key, reply_id=reply_id)
    return item, False


def receive(work, args):
    assignment = work.data["assignments"].get(args.assignment)
    if not assignment or assignment["parent"] != work.actor["id"]:
        raise ValueError("receive requires the direct parent")
    item, reused = record(work, assignment, args.session_id, args.turn_id, args.message,
                          getattr(args, "source", "caller_reported"))
    return work.response(reply=item, reused=reused)


def for_handoff(work, args, assignment, session_id):
    reply_id = getattr(args, "reply_id", None)
    message = getattr(args, "message", None)
    turn_id = getattr(args, "turn_id", None)
    if reply_id is not None:
        if message is not None or turn_id is not None:
            raise ValueError("choose an existing reply or supply a new message")
        item = work.data.get("replies", {}).get(reply_id)
        if (not item or item["assignment_id"] != args.assignment or item["session_id"] != session_id
                or item["late"]):
            raise ValueError("require a reply from this assignment and session")
        return item

    # A summary-only manual handoff is a parent report, not a verbatim host message.
    if message is None:
        if turn_id is not None:
            raise ValueError("a new turn requires --message")
        if assignment["status"] == "bound" and any(
            item["assignment_id"] == args.assignment for item in work.data.get("replies", {}).values()
        ):
            raise ValueError("select the original --reply-id or supply a new --message")
        return None
    if turn_id is None:
        turn_id = "manual-handoff"
    item, _ = record(work, assignment, session_id, turn_id, message, "caller_reported")
    if item["late"]:
        raise ValueError("conflicting handoff")
    return item
