"""Backend-neutral instance snapshots and atomic write transactions."""

import json
import re
from typing import ContextManager, Protocol
from uuid import uuid4

from .errors import InvalidRequest, InvalidState
from .idempotency import signature

CONTRACT_VERSION = "9.5"
PROJECT_DIR = "v" + CONTRACT_VERSION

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


def architecture_version(bundle):
    return signature("architecture", bundle)


def definition_id(definition):
    return "d-" + signature("definition", definition)


def guidance_version(rules):
    # Declaration order resolves ties between equally specific rules.
    return signature("guidance", list(rules.items()))


def new_snapshot(binding, inputs):
    snapshot = {"id": "i-" + uuid4().hex, **binding, "revision": 1, "inputs": inputs,
                "state": {}, "records": {}, "events": {}, "sealed": None,
                "contract_version": CONTRACT_VERSION}
    if "flow" in binding["definition"]:
        snapshot["phase"] = binding["definition"]["flow"]["initial"]
    return snapshot


def check_id(instance_id):
    if not isinstance(instance_id, str) or not INSTANCE_ID.fullmatch(instance_id):
        raise InvalidRequest("invalid instance ID")


def check_snapshot(data, instance_id):
    if not isinstance(data, dict) or data.get("id") != instance_id or "state" not in data:
        raise InvalidState(f"invalid instance document: {instance_id}")
    check_metadata(data)
    for key in ("state", "records", "events", "inputs", "bundle", "definition"):
        if not isinstance(data.get(key), dict):
            raise InvalidState(f"invalid {key} partition")
    if data.get("contract_version") != CONTRACT_VERSION:
        raise InvalidState("unsupported contract version", code="storage.version", expected=CONTRACT_VERSION,
                           actual=data.get("contract_version"))
    if architecture_version(data["bundle"]) != data["architecture"]["version"]:
        raise InvalidState("architecture snapshot version mismatch")
    if data.get("definition_id") != definition_id(data["definition"]):
        raise InvalidState("definition snapshot version mismatch")
    if "guidance" in data or "guidance_version" in data:
        if not isinstance(data.get("guidance"), dict) or data.get("guidance_version") != guidance_version(data["guidance"]):
            raise InvalidState("guidance snapshot version mismatch")
    flow = data["definition"].get("flow")
    if flow and (not isinstance(data.get("phase"), str) or data["phase"] not in flow["states"]):
        raise InvalidState("invalid flow state")
    if type(data.get("definition_revision")) is not int:
        raise InvalidState("invalid definition revision")
    if "sealed" not in data or (data["sealed"] is not None and not isinstance(data["sealed"], dict)):
        raise InvalidState("invalid seal")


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


def summary(document):
    values = document["inputs"].values()
    parts = [value if isinstance(value, str) else json.dumps(value, ensure_ascii=False) for value in values]
    text = " ".join(" · ".join(parts).split()) or document["definition"]["goal"]
    return text[:100]


def header(document):
    trial = {"trial_id": document["id"]} if document["id"].startswith("t-") else {}
    return {**trial, "summary": summary(document), "completed": document["sealed"] is not None,
            "instance_id": document["id"], "architecture": document["architecture"],
            "revision": document["revision"], "contract_version": document["contract_version"],
            "definition_id": document["definition_id"]}
