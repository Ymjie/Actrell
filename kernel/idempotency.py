"""Instance-scoped receipts, stored in the same commit as the resulting state."""

import hashlib

from .errors import InvalidState, RequestConflict
from .values import canonical


def signature(action, params):
    return hashlib.sha256(canonical([action, params]).encode()).hexdigest()


def replay(document, request_id, fingerprint):
    receipts = document["requests"]
    if request_id not in receipts:
        return None
    saved = receipts[request_id]
    if (not isinstance(saved, dict) or type(saved.get("revision")) is not int
            or not 1 <= saved["revision"] <= document["revision"] or "result" not in saved):
        raise InvalidState(f"invalid receipt: {request_id}")
    if saved.get("signature") != fingerprint:
        raise RequestConflict(request_id)
    return {"instance_id": document["id"], "revision": saved["revision"],
            "result": saved["result"], "reused": True}
