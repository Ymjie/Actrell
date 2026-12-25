"""Bind authenticated Trellis participants to the generic storage and draft contracts."""

import hashlib
import hmac
from contextlib import contextmanager

from .architectures import lookup
from .kernel import Draft, InvalidState, Location, PermissionDenied, read_json
from .kernel import Store as DocumentStore
from .lib.artifacts import Artifacts
from .lib.coordination import MemberEnvironment, check_member
from .lib.identity import Principal, check_actor


class Store(DocumentStore):
    def __init__(
        self, host, work_id, actor="main", revision=None, *,
        resuming=False, project=None, member_key=None, capacity=None, source="caller_reported",
    ):
        self.host = host
        self.project = host.project if host is not None else project
        self.actor = actor
        self.member_key = member_key
        self.source = source
        self.capacity = capacity or {}
        location = Location(self.project.state / "work", work_id, str(self.project.root), host.name if host else None)
        super().__init__(location, revision=revision, resuming=resuming)

    @contextmanager
    def locked(self, work):
        with super().locked(work):
            work.artifacts.files.verify()
            yield

    def entry_key(self, assignment_id):
        # Retries reconstruct the same entry without persisting it in a request receipt.
        secret = bytes.fromhex(read_json(self.directory / "entry.json")["seed"])
        return hmac.new(secret, assignment_id.encode(), "sha256").hexdigest()

    def read(self):
        data = super().read()
        for key in ("artifacts", "latest", "assignments", "replies", "deliveries"):
            if not isinstance(data.get(key), dict):
                raise InvalidState(f"invalid work collection: {key}")
        for key in ("main_history", "criteria", "evidence", "constraints", "decisions", "expected"):
            if not isinstance(data.get(key), list):
                raise InvalidState(f"invalid work collection: {key}")
        if not data["main_history"] or not {"host_features", "recovery_actions", "workspace", "outcome",
                                        "delivery_dir", "native"} <= data.keys():
            raise InvalidState("invalid work item fields")
        if self.host is None:
            record = data["assignments"].get(self.actor)
            expected_key = record.get("member_key_digest", "") if record else ""
            actual_key = hashlib.sha256(self.member_key.encode()).hexdigest()
            if not hmac.compare_digest(expected_key, actual_key):
                raise PermissionDenied("member key does not match the assignment")
        return data

    def load(self, request=None):
        return self.from_snapshot(self.read(), request)

    def from_snapshot(self, data, request=None):
        reply_for = None
        if self.source == "host" and request and request.action == "receive":
            reply_for = request.params.get("assignment")
        host = self.host
        if host is None:
            supported = data["host_features"]
            allowed = self.project.allowed_features(data["host"], supported)
            host = MemberEnvironment(self.project, data, allowed)
        return WorkItem(self, data, host=host, host_reply_for=reply_for)


class WorkItem(Draft):
    def __init__(self, store, data, *, host, host_reply_for=None):
        self.host = host
        self.assignment = None
        if store.actor != "main":
            self.assignment = data["assignments"][store.actor]
            check_member(data, self.assignment, host_reply_for)
        actor = Principal(store.actor, self.assignment["identity"] if self.assignment else "main", self.assignment is None)
        super().__init__(store, data, actor)
        self.architecture = data["architecture"]
        self.model = lookup(self.architecture["id"])
        if self.model.version != self.architecture["version"]:
            raise InvalidState("bound architecture version changed")
        self.observation = host.identity()
        check_actor(self)
        self.artifacts = Artifacts(self)

    @property
    def permissions(self):
        return self.model.permissions.get(self.actor.identity, ())

    @property
    def criteria(self):
        return self.data["criteria"] or [self.data["outcome"]]

    def record(self, action, result):
        """Commit a workflow's state and record its business result."""
        self.changed(action, result=result)
        return self.response(result=result)

    def response(self, **result):
        if self.hint:
            result["identity_hint"] = self.hint
        return super().response(**result)
