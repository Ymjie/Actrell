"""Bind authenticated Trellis participants to the generic storage and draft contracts."""

import hashlib
import hmac
from contextlib import contextmanager

from .architectures import lookup, new_stage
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

    def new_stage(self, *args):
        return new_stage(self.host, *args)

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
        stage = data["current_stage"]
        self.assignment = None
        if store.actor != "main":
            self.assignment = data["assignments"][store.actor]
            check_member(data, self.assignment, host_reply_for)
            stage = self.assignment["stage"]
        actor = Principal(store.actor, self.assignment["identity"] if self.assignment else "main", self.assignment is None)
        super().__init__(store, data, actor)
        self.attach(data["stages"][stage])
        self.observation = host.identity()
        check_actor(self)
        self.artifacts = Artifacts(self)

    def attach(self, stage):
        self.stage = stage
        self.model = lookup(stage["model"])
        if self.model.version != stage["version"]:
            raise InvalidState("bound model version changed", stage=stage["id"])
        self.state = self.store.read_state(stage)

    def start_stage(self, state):
        self.state = state
        if self.state:
            self.save_state()
        self.changed("activated", previous=self.initial_stage if self.base_revision else None)

    @property
    def permissions(self):
        return self.model.permissions.get(self.actor.identity, ())

    @property
    def criteria(self):
        return self.data["criteria"] or [self.data["outcome"]]

    def record(self, action, result):
        """Commit a workflow's private state together with its work item changes."""
        self.save_state()
        self.changed(action, result=result)
        return self.response(stage=self.stage["id"], result=result)

    def response(self, **result):
        if self.hint:
            result["identity_hint"] = self.hint
        return super().response(**result)
