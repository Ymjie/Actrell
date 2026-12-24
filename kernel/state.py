"""Mutable transaction-local draft and its persisted document shape."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Protocol, TypedDict

from .capabilities import Registry
from .contracts import Actor, Change, Definition, Kernel
from .declarations import identifier, read_json
from .errors import InvalidState
from .values import freeze

WORK_SCHEMA = 6


class Stage(TypedDict):
    id: str
    model: str
    version: str
    instance_id: str
    settings: dict
    uses: list[str]
    required_uses: list[str]
    features: list[str]
    stage_requirements: list[str]
    work_requirements: list[str]
    status: str
    snapshot: str | None


class Snapshot(TypedDict):
    schema_version: int
    id: str
    revision: int
    status: str
    project: str
    host: str | None
    current_stage: str
    stages: dict[str, Stage]
    requests: dict
    member_requests: dict
    extensions: dict[str, dict]


class Persistence(Protocol):
    registry: Registry
    directory: Path
    revision: int | None
    load_model: Callable[..., Definition]

    def check_revision(self, current: int) -> None: ...
    def commit(self, work: Draft, *, prepare=None) -> None: ...


class Draft:
    def __init__(self, store: Persistence, data: Snapshot, actor: Actor, model: Definition | None = None,
                 *, stage_id: str | None = None):
        self.store = store
        self.registry = store.registry
        self.data = data
        self.actor = actor
        self.base_revision = data["revision"]
        self.initial_stage = data["current_stage"]
        self.changes: dict[str, list[Change]] = {}
        self.snapshots: dict[str, dict] = {}
        self.models: dict[str, Definition] = {}
        self.states: dict[str, dict] = {}
        self.view: Kernel | None = None
        self.attach(data["stages"][stage_id or self.initial_stage], model)

    def attach(self, stage: Stage, model: Definition | None = None):
        self.stage = stage
        key = stage["id"]
        if key not in self.models:
            if not set(stage["required_uses"]) <= set(stage["uses"]):
                raise InvalidState("invalid stage capabilities", stage=key)
            model = model or self.store.load_model(stage["model"], settings=deepcopy(stage["settings"]))
            if model.version != stage["version"]:
                raise InvalidState("bound model version changed", stage=key)
            self.models[key] = model
            folder = self.store.directory / "snapshots" / identifier(stage["instance_id"])
            self.states[key] = read_json(folder / stage["snapshot"]) if stage["snapshot"] else {}
        self.model = self.models[key]
        self.uses = frozenset(stage["uses"])
        self.view = None

    @property
    def permissions(self):
        return self.model.permissions.get(self.actor.identity, [])

    def ext(self, name):
        return self.data["extensions"][name]

    def check_revision(self):
        self.store.check_revision(self.base_revision)

    def response(self, **result):
        envelope = {k: self.data[k] for k in ("revision", "status", "current_stage")}
        return {"work_id": self.data["id"], **envelope, **result}

    def changed(self, event, *, observe=True, **details):
        self.data["revision"] = self.base_revision + 1
        self.view = None
        self.changes.setdefault(self.stage["id"], []).append(Change(event, freeze(details), observe))
