"""One atomic commit point for a versioned document and its architecture state."""

import fcntl
import shutil
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path

from .declarations import identifier, names, read_json
from .errors import InvalidState, RevisionConflict
from .state import WORK_SCHEMA, Draft
from .storage import write_json


@dataclass(frozen=True, slots=True)
class Location:
    root: Path
    id: str
    project: str
    host: str | None


class ConcurrentChange(Exception):
    """The document advanced since the draft was read."""


class Store:
    def __init__(self, location: Location, *, revision=None, resuming=False):
        self.location = location
        self.work_id = identifier(location.id)
        self.directory = location.root / self.work_id
        self.path = self.directory / "work.json"
        self.revision = revision
        self.resuming = resuming

    def read(self) -> dict:
        data = read_json(self.path)
        if type(data.get("schema_version")) is not int or data["schema_version"] != WORK_SCHEMA:
            found = data.get("schema_version")
            raise ValueError(f"found schema_version {found!r}, expected schema_version {WORK_SCHEMA}")
        if not {"id", "project", "host", "revision", "architecture", "status", "outcome"} <= data.keys():
            raise InvalidState("invalid work item fields")
        if not all(isinstance(data[key], str) and data[key].strip() for key in ("host", "status", "outcome")):
            raise InvalidState("invalid work item fields")
        history = data.get("main_history")
        if not isinstance(history, list) or not history or not all(isinstance(item, dict) for item in history):
            raise InvalidState("invalid main session history")
        names(data.get("host_features"), "host_features")
        names(data.get("recovery_actions"), "recovery_actions")
        if not all(isinstance(data.get(name), dict) for name in ("architecture", "state", "requests", "member_requests")):
            raise InvalidState("invalid work item collections")
        if (
            data["id"] != self.work_id
            or data["project"] != self.location.project
            or (self.location.host is not None and data["host"] != self.location.host)
            or type(data["revision"]) is not int or data["revision"] < 1
            or not {"id", "version", "settings", "chosen_by", "reason"} <= data["architecture"].keys()
            or not isinstance(data["architecture"]["settings"], dict)
        ):
            raise ValueError("work item, project, host or architecture mismatch")
        identifier(data["architecture"]["id"])
        names(data["architecture"].get("features"), "features")
        return data

    def initialize(self, work: Draft, prepare=None):
        self.directory.mkdir(parents=True, exist_ok=False, mode=0o700)
        try:
            (self.directory / "work.lock").touch(mode=0o600)
            with prepare(work) if prepare else nullcontext():
                self.write(work)
        except BaseException:
            if not self.path.exists():
                shutil.rmtree(self.directory, ignore_errors=True)
            raise

    def check_revision(self, current):
        if self.revision is not None and self.revision != current:
            raise RevisionConflict(self.revision, current)

    @contextmanager
    def locked(self, work_item: Draft):
        # Hashing, evaluation and copying happen outside the critical section.
        with (self.directory / "work.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.read()["revision"] != work_item.base_revision:
                raise ConcurrentChange
            yield

    def write(self, work_item: Draft):
        write_json(self.path, work_item.data)

    def commit(self, work_item: Draft, *, prepare=None):
        with self.locked(work_item):
            if work_item.data["revision"] != work_item.base_revision:
                with prepare() if prepare else nullcontext():
                    self.write(work_item)
            if self.resuming:
                for path in self.directory.glob(".work.json.????????"):
                    path.unlink()
