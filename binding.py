"""Bind authenticated Trellis participants to the generic storage and draft contracts."""

import hashlib
import hmac
from contextlib import contextmanager

from .architectures import lookup
from .kernel import Draft, InvalidState, Location, PermissionDenied, read_json
from .kernel import Store as DocumentStore
from .kernel.identity import MemberEnvironment, Principal, check_actor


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
            if verify := getattr(work.model, "verify", None):
                verify(work)
            yield

    def entry_key(self, assignment_id):
        # Retries reconstruct the same entry without persisting it in a request receipt.
        secret = bytes.fromhex(read_json(self.directory / "entry.json")["seed"])
        return hmac.new(secret, assignment_id.encode(), "sha256").hexdigest()

    @staticmethod
    def model(data):
        bound = data["architecture"]
        model = lookup(bound["id"])
        if model.version != bound["version"]:
            raise InvalidState("bound architecture version changed")
        return model

    def read(self):
        data = super().read()
        model = self.model(data)
        if validate := getattr(model, "validate", None):
            validate(data["state"])
        if self.host is None:
            if not model.roles:
                raise PermissionDenied("architecture has no member roles")
            record = model.participants(data).get(self.actor)
            expected_key = record.get("member_key_digest", "") if record else ""
            actual_key = hashlib.sha256(self.member_key.encode()).hexdigest()
            if not hmac.compare_digest(expected_key, actual_key):
                raise PermissionDenied("member key does not match the assignment")
        return data

    def load(self, request=None):
        return self.from_snapshot(self.read(), request)

    def from_snapshot(self, data, request=None):
        model = self.model(data)
        participants = model.participants(data) if model.roles else {}
        host = self.host
        if host is None:
            allowed = self.project.allowed_features(data["host"], data["host_features"])
            host = MemberEnvironment(self.project, data, allowed)
        actor = Principal(self.actor, participants[self.actor]["identity"] if self.host is None else "main",
                          self.actor == "main")
        work = WorkItem(self, data, actor)
        work.host = host
        work.observation = host.identity()
        work.architecture = data["architecture"]
        work.model = model
        check_actor(work, participants)
        if attach := getattr(model, "attach", None):
            attach(work, request)
        return work


class WorkItem(Draft):
    @property
    def permissions(self):
        return tuple(name for name, spec in self.model.commands.items()
                     if not spec.internal and not spec.public and self.actor.identity in spec.roles)

    def record(self, action, result):
        """Commit an architecture's state and record its business result."""
        self.changed(action, result=result)
        return self.response(result=result)

    def response(self, **result):
        if self.hint:
            result["identity_hint"] = self.hint
        return super().response(**result)
