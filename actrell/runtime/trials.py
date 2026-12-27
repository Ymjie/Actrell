"""Resumable trial workspaces addressed by a separate instance ID prefix."""

import shutil
from contextlib import contextmanager
from uuid import uuid4

from ..catalog.definitions import read_json, timestamp
from ..kernel.errors import InvalidRequest, InvalidState, KernelError
from ..kernel.storage import (
    CONTRACT_VERSION,
    INSTANCE_ID,
    check_id,
    check_snapshot,
    header,
)
from ..storage.atomic import locked, write_json
from ..storage.registry import select_backend


class Trial:
    def __init__(self, home, key):
        check_id(key)
        if not key.startswith("t-"):
            raise InvalidRequest("expected trial ID", field="trial_id")
        self.root = home / "trials" / CONTRACT_VERSION / key
        self.key = key
        self.meta = self.root / "trial.json"
        self.lock = self.root.parent / ".locks" / key

    def _metadata(self):
        if self.root.is_symlink() or not self.meta.is_file():
            raise InvalidState("unknown trial", code="trial.missing", ref=self.key)
        data = read_json(self.meta)
        if not isinstance(data, dict) or data.get("trial_id") != self.key:
            raise InvalidState("invalid trial metadata")
        return data

    def _storage(self, backend):
        return select_backend(self.root, {"backend": backend, "path": "instances", "timeout_ms": 5000})[1]

    def create(self, document, backend):
        with locked(self.lock):
            self.root.mkdir(exist_ok=True)
            if self.meta.exists():
                raise InvalidState("trial already exists")
            try:
                self._storage(backend).create(document)
                write_json(self.meta, {"trial_id": self.key, "backend": backend,
                                       "created": timestamp(), "rejections": 0})
            except BaseException:
                shutil.rmtree(self.root, ignore_errors=True)
                raise

    def read(self, key):
        with locked(self.lock):
            return self._storage(self._metadata()["backend"]).read(key)

    @contextmanager
    def transaction(self, key, *, readonly=False):
        with locked(self.lock):
            meta = self._metadata()
            try:
                with self._storage(meta["backend"]).transaction(key) as tx:
                    yield tx
            except KernelError:
                if not readonly:
                    meta["rejections"] += 1
                    write_json(self.meta, meta)
                raise

    def remove(self):
        with locked(self.lock):
            self._metadata()
            retired = self.root.with_name(".removed-" + uuid4().hex)
            self.root.rename(retired)
        shutil.rmtree(retired)
        return {"removed": self.key}

    def summary(self):
        meta = self._metadata()
        doc = self._storage(meta["backend"]).read(self.key)
        check_snapshot(doc, self.key)
        events = doc["events"].values()
        performed = sorted({event["action"] for event in events if not event.get("maintenance")})
        return {**meta, **header(doc), "completed": doc["sealed"] is not None, "performed": performed,
                "maintenance_writes": sum(bool(event.get("maintenance")) for event in events)}


def list_trials(home):
    root = home / "trials" / CONTRACT_VERSION
    if not root.exists():
        return []
    items = []
    for path in sorted(root.glob("t-*")):
        if not INSTANCE_ID.fullmatch(path.name):
            continue
        trial = Trial(home, path.name)
        with locked(trial.lock):
            if trial.meta.is_file():
                items.append(trial.summary())
    return items
