"""Durable WorkItem snapshots. The work.json file is the only commit point."""

from __future__ import annotations

import fcntl
import hashlib
import hmac
import json
import re
import shutil
from contextlib import contextmanager
from copy import deepcopy
from uuid import uuid4

from .architectures import Change
from .artifacts import Artifacts
from .capabilities import CAPABILITIES
from .coordination import MemberEnvironment, check_member
from ..kernel.declarations import identifier, names, read_json
from ..kernel.errors import InvalidState, PermissionDenied, RequestConflict, RevisionConflict
from .policy import freeze, observe
from ..kernel.storage import write_json

WORK_SCHEMA = 5


def nonempty(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonempty string")
    return value.strip()


def distinct(values):
    return list(dict.fromkeys(values))


def signature(payload):
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def new_stage(model, chosen_by, name, reason, number, requirements, inherited, local, required_uses):
    local = distinct(names(local, "stage requirements"))
    if missing := required_uses.difference(model.uses):
        raise InvalidState(f"{model.name} lacks required capabilities in uses: {sorted(missing)}")
    return {
        "id": f"s{number}",
        "name": nonempty(name),
        "architecture": model.name,
        "version": model.version,
        "chosen_by": chosen_by,
        "reason": nonempty(reason),
        "instance_id": "org-" + uuid4().hex,
        "settings": deepcopy(model.settings),
        "default_criterion": model.default_criterion,
        "uses": list(model.uses),
        "required_uses": sorted(required_uses),
        "status": "active",
        "inherited": inherited,
        "snapshot": None,
        "stage_requirements": local,
        "work_requirements": list(requirements),
        "features": distinct([*model.required_features, *requirements, *local]),
    }


class ConcurrentChange(Exception):
    """The caller may re-evaluate a side-effect-free command against a fresh snapshot."""


class Store:
    def __init__(
        self, host, work_id, load_model, actor="main", revision=None, *,
        resuming=False, project=None, member_key=None, capacity=None, source="caller_reported",
    ):
        self.load_model = load_model
        self.host = host
        self.project = host.project if host is not None else project
        self.actor = actor
        self.member_key = member_key
        self.source = source
        self.capacity = capacity or {}
        self.revision = revision
        self.resuming = resuming
        self.work_id = identifier(work_id)
        self.directory = self.project.state / "work" / self.work_id
        self.path = self.directory / "work.json"

    def entry_key(self, assignment_id):
        # Retries reconstruct the same entry without persisting it in a request receipt.
        secret = bytes.fromhex(read_json(self.directory / "entry.json")["seed"])
        return hmac.new(secret, assignment_id.encode(), "sha256").hexdigest()

    def read(self):
        data = read_json(self.path)
        if type(data.get("schema_version")) is not int or data["schema_version"] != WORK_SCHEMA:
            found = data.get("schema_version")
            raise ValueError(f"found schema_version {found!r}, expected schema_version {WORK_SCHEMA}")
        if (
            data.get("work_id") != self.work_id
            or data.get("project") != str(self.project.root)
            or (self.host is not None and data.get("host") != self.host.name)
            or type(data.get("revision")) is not int
            or data.get("current_stage") not in data.get("stages", {})
        ):
            raise ValueError("work item, project, host or stage mismatch")
        for key, stage in data["stages"].items():
            if "uses" not in stage or "required_uses" not in stage:
                raise InvalidState("incompatible stage format: missing uses declaration", stage=key)
        if self.host is None:
            record = data["assignments"].get(self.actor)
            expected_key = record.get("member_key_digest", "") if record else ""
            actual_key = hashlib.sha256(self.member_key.encode()).hexdigest()
            if not hmac.compare_digest(expected_key, actual_key):
                raise PermissionDenied("member key does not match the assignment")
        return data

    def check_revision(self, current):
        if self.revision is not None and self.revision != current:
            raise RevisionConflict(self.revision, current)

    def load(self, *, reply_for=None):
        return self.from_snapshot(self.read(), host_reply_for=reply_for if self.source == "host" else None)

    def from_snapshot(self, data, *, host_reply_for=None):
        """Open a snapshot authenticated by read(), including after a binding wait."""
        host = self.host if self.host is not None else MemberEnvironment(self.project, data)
        return WorkItem(self, data, host=host, host_reply_for=host_reply_for)

    @contextmanager
    def locked(self, work_item):
        # Hashing, driver evaluation and copying happen outside the critical section.
        with (self.directory / "work.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.read()["revision"] != work_item.base_revision:
                raise ConcurrentChange
            work_item.artifacts.files.verify()
            yield

    def write(self, work_item):
        for key, state in work_item.snapshots.items():
            stage = work_item.data["stages"][key]
            folder = self.directory / "architecture" / identifier(stage["instance_id"])
            snapshot = f"r{work_item.data['revision']}.json"
            write_json(folder / snapshot, state)
            stage["snapshot"] = snapshot
        write_json(self.path, work_item.data)

    def commit(self, work_item, *, prepare=None):
        observe(work_item)
        with self.locked(work_item):
            if work_item.data["revision"] != work_item.base_revision:
                if prepare:
                    prepare()
                self.write(work_item)
            if self.resuming:
                self.clean_interrupted_writes(work_item.data)

    def clean_interrupted_writes(self, data):
        # Only generated instance names and uncommitted snapshot files are ours to remove.
        instances = {s["instance_id"] for s in data["stages"].values()}
        for folder in (self.directory / "architecture").glob("org-*"):
            if folder.is_symlink() or not re.fullmatch(r"org-[0-9a-f]{32}", folder.name):
                continue
            if folder.name not in instances:
                shutil.rmtree(folder)
                continue
            for path in folder.iterdir():
                match = re.fullmatch(r"r([0-9]+)[.]json", path.name)
                if match and int(match.group(1)) > data["revision"]:
                    path.unlink()
                elif re.fullmatch(r"[.]r[0-9]+[.]json[.][a-z0-9_]{8}", path.name):
                    path.unlink()
        for path in self.directory.glob(".work.json.????????"):
            path.unlink()


class WorkItem:
    def __init__(self, store, data, model=None, *, host=None, host_reply_for=None):
        self.store = store
        self.host = store.host if host is None else host
        self.data = data
        self.directory = store.directory
        self.base_revision = data["revision"]
        self.initial_stage = data["current_stage"]
        stage = self.initial_stage
        self.assignment = None
        if store.actor != "main":
            self.assignment = data["assignments"][store.actor]
            check_member(data, self.assignment, host_reply_for)
            stage = self.assignment["stage"]
        self.actor = {"id": store.actor, "identity": self.assignment["identity"] if self.assignment else "main"}
        self.observation = self.host.identity()
        self.check_actor()
        self.artifacts = Artifacts(self)
        self.changes = {}
        self.snapshots = {}
        self.models = {}
        self.states = {}
        self.closed = {}
        self.attach(data["stages"][stage], model)

    def attach(self, stage, model=None):
        self.stage = stage
        key = stage["id"]
        if key not in self.models:
            if not set(stage["required_uses"]) <= set(stage["uses"]) <= CAPABILITIES:
                raise InvalidState("invalid stage capabilities", stage=key)
            model = model or self.store.load_model(stage["architecture"], settings=deepcopy(stage["settings"]))
            if model.version != stage["version"]:
                raise InvalidState("bound architecture version changed", stage=key)
            self.models[key] = model
            folder = self.directory / "architecture" / identifier(stage["instance_id"])
            self.states[key] = read_json(folder / stage["snapshot"]) if stage["snapshot"] else {}
        self.architecture = self.models[key]
        self.uses = frozenset(stage["uses"])
        self.view = None

    @property
    def criteria(self):
        if not self.data["criteria"] and self.stage["default_criterion"] == "outcome":
            return [self.data["outcome"]]
        return self.data["criteria"]

    @property
    def permissions(self):
        return self.architecture.permissions.get(self.actor["identity"], [])

    def check_actor(self):
        observed = self.observation
        session = observed.get("session_id")
        thread = observed.get("thread_id")
        self.hint = None
        for key, record in self.data["assignments"].items():
            if (
                record["status"] == "bound"
                and thread
                and record.get("thread_id") == thread
                and key != self.store.actor
            ):
                self.hint = f"thread reported for assignment {key}"
        if not observed.get("verified"):
            return
        if not session:
            raise PermissionDenied("verified host identity needs a session_id")
        if not self.assignment:
            for key, record in self.data["assignments"].items():
                if session == record.get("session_id"):
                    raise PermissionDenied(f"bound host session belongs to assignment {key}")
            saved = self.data["main_history"][-1]
            if (
                saved.get("verified")
                and saved.get("session_id") != session
                and not (self.store.resuming and observed.get("takeover"))
            ):
                raise PermissionDenied("host must attest the new main session for resume")

    def check_revision(self):
        self.store.check_revision(self.base_revision)

    def replay(self, request_id, action, payload):
        if not request_id:
            self.check_revision()
            return None
        requests = (
            self.data["member_requests"].get(self.actor["id"], {})
            if self.assignment else self.data["requests"]
        )
        saved = requests.get(nonempty(request_id))
        if saved:
            if saved["actor"] != self.actor["id"] or saved["action"] != action:
                raise RequestConflict(request_id, "action", action=action)
            if saved["signature"] != signature(payload):
                raise RequestConflict(request_id, "parameters", action=action)
            if saved["instance_id"] != self.data["stages"][saved["stage"]]["instance_id"]:
                raise RequestConflict(request_id, "instance", action=action)
            if action == "transition":
                if self.store.revision != saved["revision"] - 1:
                    raise RequestConflict(request_id, "revision", action=action)
            elif saved["instance_id"] != self.stage["instance_id"]:
                raise RequestConflict(request_id, "instance", action=action)
            return saved
        self.check_revision()
        return None

    def remember(self, request_id, action, payload, result):
        if request_id:
            requests = self.data["requests"]
            if self.assignment:
                requests = self.data["member_requests"].setdefault(self.actor["id"], {})
            target_stage = self.initial_stage if action == "transition" else self.stage["id"]
            requests[nonempty(request_id)] = {
                "action": action,
                "actor": self.actor["id"],
                "stage": target_stage,
                "instance_id": self.data["stages"][target_stage]["instance_id"],
                "signature": signature(payload),
                "revision": self.data["revision"],
                "result": deepcopy(result),
            }

    def response(self, **result):
        envelope = {k: self.data[k] for k in ("work_id", "revision", "status", "current_stage")}
        if self.hint:
            envelope["identity_hint"] = self.hint
        return {**envelope, **result}

    def changed(self, event, **details):
        self.data["revision"] = self.base_revision + 1
        self.view = None
        self.changes.setdefault(self.stage["id"], []).append(Change(event, freeze(details)))

    def remaining_capacity(self, field):
        reported = [value for value in (self.observation.get(field), self.store.capacity.get(field)) if value is not None]
        if any(type(value) is not int or value < 0 for value in reported):
            raise ValueError(f"{field} must be a nonnegative count")
        return min(reported, default=None)
