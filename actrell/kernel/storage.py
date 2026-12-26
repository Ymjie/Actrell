"""Backend-neutral instance snapshots and atomic write transactions."""

import re
from typing import ContextManager, Protocol
from uuid import uuid4

from .errors import InvalidRequest, InvalidState
from .idempotency import signature

CONTRACT_VERSION = "6.3"

INSTANCE_ID = re.compile(r"[it]-[0-9a-f]{32}")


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


def architecture_version(bundle):
    return signature("architecture", bundle)


def definition_id(version, definition):
    return "d-" + signature("definition", [version, CONTRACT_VERSION, definition])


def new_snapshot(binding, inputs):
    return {"id": "i-" + uuid4().hex, **binding, "revision": 1, "inputs": inputs, "roles": {},
            "state": {"current": {}, "final": None}, "works": {}, "results": {}, "memories": {},
            "events": [], "sealed": None, "delivery": None, "contract_version": CONTRACT_VERSION,
            **{name: {} for name in PARTITIONS}}


def check_id(instance_id):
    if not isinstance(instance_id, str) or not INSTANCE_ID.fullmatch(instance_id):
        raise InvalidRequest("invalid instance ID")


def check_snapshot(data, instance_id):
    if not isinstance(data, dict) or data.get("id") != instance_id or "state" not in data:
        raise InvalidState(f"invalid instance document: {instance_id}")
    check_metadata(data)
    for key in ("works", "results", "memories", "roles", "state", "inputs", "bundle", "definition", *PARTITIONS):
        if not isinstance(data.get(key), dict):
            raise InvalidState(f"invalid {key} partition")
    if data.get("contract_version") != CONTRACT_VERSION:
        raise InvalidState("unsupported contract version", code="storage.version", expected=CONTRACT_VERSION,
                           actual=data.get("contract_version"))
    if architecture_version(data["bundle"]) != data["architecture"]["version"]:
        raise InvalidState("architecture snapshot version mismatch")
    if data.get("definition_id") != definition_id(data["architecture"]["version"], data["definition"]):
        raise InvalidState("definition snapshot version mismatch")
    if "delivery" not in data or (data["delivery"] is not None and not isinstance(data["delivery"], dict)):
        raise InvalidState("invalid delivery")
    if type(data.get("definition_revision")) is not int:
        raise InvalidState("invalid definition revision")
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
    trial = {"trial_id": document["id"]} if document["id"].startswith("t-") else {}
    return {**trial, "instance_id": document["id"], "architecture": document["architecture"],
            "revision": document["revision"], "contract_version": CONTRACT_VERSION,
            "definition_id": document["definition_id"]}
