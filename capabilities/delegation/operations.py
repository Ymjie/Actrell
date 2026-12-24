"""Authorized changes proposed by a policy in the initiating transaction."""

from ...kernel.errors import PermissionDenied
from ...kernel.values import nonempty
from .context import has_children


def target(work, payload):
    key = nonempty(payload.get("assignment_id"))
    record = work.ext("delegation")["assignments"].get(key)
    if not record or record["instance_id"] != work.stage["instance_id"]:
        raise ValueError("operation requires an assignment in the current instance")
    return key, record, record["parent"] == work.actor.id


def grant_inputs(work, payload, action):
    key, record, parent = target(work, payload)
    refs = payload.get("refs")
    if not parent or record["status"] != "bound":
        raise PermissionDenied("grant requires your bound direct child")
    if not isinstance(refs, (tuple, list)) or not refs:
        raise ValueError("grant requires versions")
    granted = []
    replaced = []
    for value in refs:
        ref = nonempty(value)
        artifact = work.artifacts.require(ref)
        if ref not in record["inputs"]:
            for old in list(record["inputs"]):
                if work.artifacts.items[old]["name"] == artifact["name"]:
                    del record["inputs"][old]
                    replaced.append(old)
            record["inputs"][ref] = artifact["path"]
            granted.append(ref)
    if granted:
        work.changed("inputs-granted", id=key, refs=granted, replaced=replaced)


def close_assignment(work, payload, action):
    key, record, parent = target(work, payload)
    if action == "deliver":
        raise ValueError("delivery cannot close assignments")
    if not parent and work.assignment:
        raise PermissionDenied("cannot close another member's assignment")
    if record["status"] not in ("prepared", "bound") or has_children(work, key):
        raise ValueError("closed assignment or outstanding children")
    reason = nonempty(payload.get("reason"))
    record.update(status="withdrawn", reason=reason, closed_revision=work.base_revision + 1,
                  host_cleanup="pending")
    work.closed[key] = reason
    work.changed("closed", id=key, reason=reason)
