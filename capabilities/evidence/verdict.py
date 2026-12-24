"""Validity of an adoption decision and its selected versions."""


def received(request, item):
    if not request or request["status"] != "returned":
        return False
    reply = request["reply"]
    return (
        request["instance_id"] == item["instance_id"]
        and reply["session_id"] == request["session_id"]
        and reply["verdict"] == "accepted"
        and reply["artifacts"].get(item["ref"]) == item["digest"]
    )


def record_verdict(work_item, request, reply, stale):
    if stale and reply["verdict"] == "accepted":
        raise ValueError("stale inputs or outputs, use partial or withdraw")
    request.update(status="returned", reply=reply, returned_revision=work_item.base_revision + 1)
    if reply["verdict"] == "accepted" and work_item.artifacts.stale(reply["artifacts"]):
        raise ValueError("include the parent drafts used by child outputs in the accepted handoff")
