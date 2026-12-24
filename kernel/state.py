"""Mutable state scoped to one optimistic transaction."""

from typing import TypedDict

WORK_SCHEMA = 7


class Stage(TypedDict):
    id: str
    model: str
    version: str
    instance_id: str
    settings: dict
    features: list[str]
    stage_requirements: list[str]
    work_requirements: list[str]
    status: str
    snapshot: str | None


class Draft:
    def __init__(self, store, data, actor):
        self.store = store
        self.data = data
        self.actor = actor
        self.base_revision = data["revision"]
        self.initial_stage = data["current_stage"]
        self.changes = []
        self.snapshots = {}

    def check_revision(self):
        self.store.check_revision(self.base_revision)

    def response(self, **result):
        header = {key: self.data[key] for key in ("revision", "status", "current_stage")}
        return {"work_id": self.data["id"], **header, **result}

    def changed(self, event, **details):
        self.data["revision"] = self.base_revision + 1
        self.changes.append({"stage": self.stage["id"], "event": event, **details})

    def save_state(self):
        self.snapshots[self.stage["id"]] = self.state
