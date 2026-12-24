"""Assignment history scoped to the authenticated participant."""

from .facts import accepted_refs, assignment_progress, receipt_inputs


def related_assignments(work, assignment_id, binding=None):
    assignments = work.data["assignments"]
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


def team_node(work_item, item):
    node = {
        name: item.get(name)
        for name in (
            "assignment_id",
            "task_key",
            "outputs",
            "parent",
            "role",
            "stage",
            "responsibility",
            "status",
            "session_id",
            "thread_id",
            "source",
            "launch",
            "reason",
            "closed_revision",
            "host_cleanup",
        )
    }
    reply = item.get("reply", {})
    outputs = reply.get("artifacts", {})
    node.update(
        verdict=reply.get("verdict"),
        accepted_refs=[],
        stale=work_item.artifacts.stale(outputs or receipt_inputs(work_item, item)),
        verification=item.get("verification", "unconfirmed"),
    )
    return node


def team(work_item, stage=None, *, detail=False):
    table = work_item.data["assignments"]
    nodes = []
    review = set()
    for item in table.values():
        if stage and item["stage"] != stage:
            continue
        if work_item.assignment:
            current = item
            while current and current["assignment_id"] != work_item.actor.id:
                current = table.get(current["parent"])
            if not current:
                continue
        node = team_node(work_item, item)
        reply = item.get("reply")
        if not work_item.assignment or item["parent"] == work_item.actor.id:
            review.add(item["assignment_id"])
            if detail and reply:
                node["handoff"] = reply
        elif reply:
            node["accepted_refs"] = list(accepted_refs(work_item, item["assignment_id"]))
        nodes.append(node)
    progress = assignment_progress(work_item, review)
    for node in nodes:
        node.update(progress.get(node["assignment_id"], {}))
    result = work_item.response(team=nodes)
    if detail:
        result["replies"] = {
            key: reply for key, reply in work_item.data["replies"].items()
            if reply["assignment_id"] in review
        }
    return result
