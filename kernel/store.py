"""One atomic commit point for a versioned document and immutable snapshots."""

import fcntl
import re
import shutil
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path

from .capabilities import Registry
from .contracts import Actor, Definition, Request
from .declarations import identifier, read_json
from .errors import InvalidState, RevisionConflict
from .state import Draft, Snapshot, Stage, WORK_SCHEMA
from .storage import write_json


@dataclass(frozen=True, slots=True)
class Location:
    root: Path
    id: str
    project: str
    host: str | None


class ConcurrentChange(Exception):
    """The document advanced since the draft was read."""


def validate_stage(key: str, stage: Stage, revision: int):
    if not isinstance(stage, dict) or not Stage.__required_keys__ <= stage.keys() or stage["id"] != key:
        raise InvalidState("incompatible stage format", stage=key)
    identifier(stage["instance_id"])
    if stage["snapshot"] is None:
        return
    name = stage["snapshot"]
    match = isinstance(name, str) and re.fullmatch(r"r([1-9][0-9]*)[.]json", name)
    if not match or int(match.group(1)) > revision:
        raise InvalidState("invalid snapshot reference", stage=key)


class Store:
    def __init__(self, location: Location, load_model, actor: Actor | None, *, registry: Registry | None = None,
                 revision: int | None = None, resuming=False):
        self.location = location
        self.work_id = identifier(location.id)
        self.directory = location.root / self.work_id
        self.path = self.directory / "work.json"
        self.load_model = load_model
        self.principal = actor
        self.registry = registry if registry is not None else Registry()
        self.revision = revision
        self.resuming = resuming

    def read(self) -> Snapshot:
        data = read_json(self.path)
        if type(data.get("schema_version")) is not int or data["schema_version"] != WORK_SCHEMA:
            found = data.get("schema_version")
            raise ValueError(f"found schema_version {found!r}, expected schema_version {WORK_SCHEMA}")
        if data.keys() != Snapshot.__required_keys__:
            raise InvalidState("invalid work item fields")
        if not all(isinstance(data[name], dict) for name in ("stages", "requests", "member_requests", "extensions")):
            raise InvalidState("invalid work item collections")
        if (
            data["id"] != self.work_id
            or data["project"] != self.location.project
            or (self.location.host is not None and data["host"] != self.location.host)
            or type(data["revision"]) is not int or data["revision"] < 1
            or not isinstance(data["current_stage"], str) or data["current_stage"] not in data["stages"]
        ):
            raise ValueError("work item, project, host or stage mismatch")
        for key, stage in data["stages"].items():
            validate_stage(key, stage, data["revision"])
        if data["extensions"].keys() != self.registry.plugins.keys():
            raise InvalidState("extension set does not match the registry")
        return data

    def read_state(self, stage: Stage) -> dict:
        if stage["snapshot"] is None:
            return {}
        folder = self.directory / "snapshots" / identifier(stage["instance_id"])
        return read_json(folder / stage["snapshot"])

    def from_snapshot(self, data: Snapshot, model: Definition | None = None, request: Request | None = None):
        if self.principal is None:
            raise InvalidState("actor required")
        return Draft(self, data, self.principal, model)

    def load(self, request: Request | None = None) -> Draft:
        return self.from_snapshot(self.read(), request=request)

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
        # Hashing, driver evaluation and copying happen outside the critical section.
        with (self.directory / "work.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.read()["revision"] != work_item.base_revision:
                raise ConcurrentChange
            work_item.registry.verify(work_item)
            yield

    def write(self, work_item: Draft):
        for key, state in work_item.snapshots.items():
            stage = work_item.data["stages"][key]
            folder = self.directory / "snapshots" / identifier(stage["instance_id"])
            snapshot = f"r{work_item.data['revision']}.json"
            write_json(folder / snapshot, state)
            stage["snapshot"] = snapshot
        write_json(self.path, work_item.data)

    def commit(self, work_item: Draft, *, prepare=None):
        with self.locked(work_item):
            if work_item.data["revision"] != work_item.base_revision:
                with prepare() if prepare else nullcontext():
                    self.write(work_item)
            if self.resuming:
                self.clean_interrupted_writes(work_item.data)

    def clean_interrupted_writes(self, data):
        # Only generated instance names and uncommitted snapshot files are ours to remove.
        instances = {s["instance_id"] for s in data["stages"].values()}
        for folder in (self.directory / "snapshots").glob("inst-*"):
            if folder.is_symlink() or not re.fullmatch(r"inst-[0-9a-f]{32}", folder.name):
                continue
            if folder.name not in instances:
                shutil.rmtree(folder)
                continue
            clean_snapshots(folder, data["revision"])
        for path in self.directory.glob(".work.json.????????"):
            path.unlink()


def clean_snapshots(folder: Path, revision: int):
    for path in folder.iterdir():
        match = re.fullmatch(r"r([0-9]+)[.]json", path.name)
        if match and int(match.group(1)) > revision:
            path.unlink()
        elif re.fullmatch(r"[.]r[0-9]+[.]json[.][a-z0-9_]{8}", path.name):
            path.unlink()
