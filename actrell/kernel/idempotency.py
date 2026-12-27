"""Instance-scoped receipts, stored in the same commit as the resulting state."""

import hashlib

from .errors import InvalidState, RequestConflict
from .values import canonical


def signature(action, params):
    return hashlib.sha256(canonical([action, params]).encode()).hexdigest()


def replay(document, request_id, fingerprint, saved):
    if saved is None:
        return None
    if (not isinstance(saved, dict) or type(saved.get("revision")) is not int
            or not 1 <= saved["revision"] <= document["revision"] or "result" not in saved):
        raise InvalidState(f"invalid receipt: {request_id}")
    if saved.get("signature") != fingerprint:
        conflict = RequestConflict(request_id)
        conflict.violation["parameters"]["instance_id"] = document["id"]
        raise conflict
    return {"instance_id": document["id"], "revision": saved["revision"],
            **{k: v for k, v in saved["result"].items() if k != "actor"}, "reused": True}
