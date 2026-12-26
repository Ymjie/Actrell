"""Backend-neutral instance snapshots and atomic write transactions."""

import re
from typing import ContextManager, Protocol
from uuid import uuid4

from .errors import InvalidRequest, InvalidState

INSTANCE_ID = re.compile(r"i-[0-9a-f]{32}")


class Transaction(Protocol):
    """One isolated draft, loaded after acquiring exclusive write access."""

    snapshot: dict

    def receipt(self, request_id: str) -> dict | None:
        """Return one saved receipt, or None for a new request."""
        ...

    def commit(self, request_id: str | None, receipt: dict | None) -> None:
        """Atomically persist the draft and optional receipt before returning."""
        ...


class Storage(Protocol):
    def create(self, snapshot: dict) -> None:
        """Persist a new snapshot with no receipts. Reject duplicate IDs."""
        ...

    def instances(self) -> list[dict]:
        """List detached instance headers in ID order."""
        ...

    def read(self, instance_id: str) -> dict:
        """Return an independent copy of the current snapshot."""
        ...

    def transaction(self, instance_id: str) -> ContextManager[Transaction]:
        """Serialize writers and discard the draft on exit without commit."""
        ...


PARTITIONS = ("business", "work_types", "decisions", "history", "obligations", "resources")


def restore_partitions(document):
    for key in PARTITIONS:
        if not isinstance(document.setdefault(key, {}), dict):
            raise InvalidState(f"invalid {key} partition")
    if "delivery" not in document:
        final = document["state"].get("final")
        document["delivery"] = None
        if final:
            result = document["results"][final]
            document["delivery"] = {"results": [final], "version": 1, "valid": True,
                                    "by": result["author"], "rationale": document["works"][result["work_id"]]["objective"]}


def new_snapshot(binding, inputs):
    return {"id": "i-" + uuid4().hex, **binding, "revision": 1, "inputs": inputs, "roles": {},
            "state": {"current": {}, "final": None}, "works": {}, "results": {}, "memories": {},
            "events": [], "sealed": None}


def check_id(instance_id):
    if not isinstance(instance_id, str) or not INSTANCE_ID.fullmatch(instance_id):
        raise InvalidRequest("invalid instance ID")


def check_snapshot(data, instance_id):
    if not isinstance(data, dict) or data.get("id") != instance_id or "state" not in data:
        raise InvalidState(f"invalid instance document: {instance_id}")
    check_metadata(data)
    for key in ("works", "results", "memories", "roles", "state", "inputs", "bundle", "definition"):
        if not isinstance(data.get(key), dict):
            raise InvalidState(f"invalid {key} partition")
    if "sealed" not in data or (data["sealed"] is not None and not isinstance(data["sealed"], dict)):
        raise InvalidState("invalid seal")
    if not isinstance(data.get("events"), list):
        raise InvalidState("missing runtime partitions")


def check_metadata(data):
    instance_id = data.get("id")
    if (not isinstance(instance_id, str) or not INSTANCE_ID.fullmatch(instance_id)
            or type(data.get("revision")) is not int or data["revision"] < 1):
        raise InvalidState(f"invalid instance document: {instance_id}")
    identity = data.get("architecture")
    if not isinstance(identity, dict) or not all(
        isinstance(identity.get(key), str) and identity[key] for key in ("name", "version")
    ):
        raise InvalidState(f"invalid architecture binding: {instance_id}")


def header(document):
    return {"instance_id": document["id"], "architecture": document["architecture"],
            "revision": document["revision"]}
