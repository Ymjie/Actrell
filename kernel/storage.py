"""One authoritative, atomically replaced snapshot and one stable lock per instance."""

import fcntl
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .errors import InvalidRequest, InvalidState
from .values import plain

SCHEMA = 1
INSTANCE_ID = re.compile(r"i-[0-9a-f]{32}")


def sync_directory(directory):
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def write_json(path: Path, payload: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump(payload, output, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(tmp, path)
        sync_directory(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def unique_fields(items):
    result = dict(items)
    if len(result) != len(items):
        raise InvalidState("duplicate JSON field")
    return result


def header(document):
    return {"instance_id": document["id"], "architecture": document["architecture"],
            "revision": document["revision"]}


class Store:
    def __init__(self, root, instance_id):
        if not isinstance(instance_id, str) or not INSTANCE_ID.fullmatch(instance_id):
            raise InvalidRequest("invalid instance ID")
        self.id = instance_id
        self.directory = root / instance_id
        self.path = self.directory / "instance.json"
        self.lock = self.directory / "instance.lock"
        if self.directory.is_symlink() or self.path.is_symlink() or self.lock.is_symlink():
            raise InvalidState("invalid instance path")

    @classmethod
    def create(cls, root, architecture, state):
        store = cls(root, "i-" + uuid4().hex)
        store.directory.mkdir(parents=True, mode=0o700)
        try:
            store.lock.touch(mode=0o600, exist_ok=False)
            write_json(store.path, {
                "schema_version": SCHEMA, "id": store.id, "architecture": architecture,
                "revision": 1, "state": state, "requests": {},
            })
            sync_directory(root)
        except BaseException:
            if not store.path.exists():
                shutil.rmtree(store.directory, ignore_errors=True)
            raise
        return store

    def read(self):
        try:
            data = plain(json.loads(self.path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields))
        except (ValueError, OSError) as error:
            raise InvalidState(f"cannot read instance {self.id}: {error}") from error
        if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
                or data["schema_version"] != SCHEMA):
            raise InvalidState(f"unsupported instance schema for {self.id}")
        if (data.get("id") != self.id or type(data.get("revision")) is not int or data["revision"] < 1
                or not isinstance(data.get("requests"), dict) or "state" not in data):
            raise InvalidState(f"invalid instance document: {self.id}")
        identity = data.get("architecture")
        if not isinstance(identity, dict) or not all(
            isinstance(identity.get(key), str) and identity[key] for key in ("name", "version")
        ):
            raise InvalidState(f"invalid architecture binding: {self.id}")
        return data

    @contextmanager
    def locked(self):
        # The document can be replaced while a caller waits. Always load it after locking.
        with self.lock.open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            for tmp in self.directory.glob(".instance.json.????????"):
                tmp.unlink(missing_ok=True)
            yield

    def commit(self, document):
        write_json(self.path, document)
