"""Bind authenticated Trellis participants to the generic storage and draft contracts."""

import hashlib
import hmac

from ...kernel.contracts import Actor
from ...kernel.declarations import read_json
from ...kernel.errors import InvalidState, PermissionDenied
from ...kernel.state import Draft
from ...kernel.store import Location, Store as DocumentStore
from ..delegation.coordination import MemberEnvironment, check_member
from ..delegation.identity import check_actor
from ..provenance.artifacts import Artifacts
from .manifest import CAPABILITIES
from .requests import REGISTRY


class Store(DocumentStore):
    def __init__(
        self, host, work_id, load_model, actor="main", revision=None, *,
        resuming=False, project=None, member_key=None, capacity=None, source="caller_reported",
    ):
        self.host = host
        self.project = host.project if host is not None else project
        self.actor = actor
        self.member_key = member_key
        self.source = source
        self.capacity = capacity or {}
        location = Location(self.project.state / "work", work_id, str(self.project.root), host.name if host else None)
        super().__init__(location, load_model, None, registry=REGISTRY, revision=revision, resuming=resuming)

    def entry_key(self, assignment_id):
        # Retries reconstruct the same entry without persisting it in a request receipt.
        secret = bytes.fromhex(read_json(self.directory / "entry.json")["seed"])
        return hmac.new(secret, assignment_id.encode(), "sha256").hexdigest()

    def read(self):
        data = super().read()
        if self.host is None:
            record = data["extensions"]["delegation"]["assignments"].get(self.actor)
            expected_key = record.get("member_key_digest", "") if record else ""
            actual_key = hashlib.sha256(self.member_key.encode()).hexdigest()
            if not hmac.compare_digest(expected_key, actual_key):
                raise PermissionDenied("member key does not match the assignment")
        return data

    def from_snapshot(self, data, model=None, request=None):
        reply_for = None
        if self.source == "host" and request and request.action == "receive":
            reply_for = request.params.get("assignment")
        host = self.host
        if host is None:
            supported = data["extensions"]["delegation"]["host_features"]
            allowed = self.project.allowed_features(data["host"], supported)
            host = MemberEnvironment(self.project, data, allowed)
        return WorkItem(self, data, model, host=host, host_reply_for=reply_for)


class WorkItem(Draft):
    def __init__(self, store, data, model=None, *, host, host_reply_for=None):
        self.host = host
        stage = data["current_stage"]
        self.assignment = None
        if store.actor != "main":
            self.assignment = data["extensions"]["delegation"]["assignments"][store.actor]
            check_member(data, self.assignment, host_reply_for)
            stage = self.assignment["stage"]
        actor = Actor(store.actor, self.assignment["identity"] if self.assignment else "main",
                           self.assignment is None, frozenset(self.host.allowed))
        super().__init__(store, data, actor, model, stage_id=stage)
        self.observation = self.host.identity()
        check_actor(self)
        self.artifacts = Artifacts(self)
        self.closed = {}

    def attach(self, stage, model=None):
        if not set(stage["uses"]) <= CAPABILITIES:
            raise InvalidState("invalid stage capabilities", stage=stage["id"])
        super().attach(stage, model)

    @property
    def criteria(self):
        if not self.ext("evidence")["criteria"] and self.stage["default_criterion"] == "outcome":
            return [self.ext("delegation")["outcome"]]
        return self.ext("evidence")["criteria"]

    def response(self, **result):
        if self.hint:
            result["identity_hint"] = self.hint
        if self.closed:
            result["close_assignments"] = dict(self.closed)
        return super().response(**result)
