"""One authoritative, atomically replaced snapshot and one stable lock per instance."""

import fcntl
import json
import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from ..kernel.errors import InvalidState, StorageBusy
from ..kernel.storage import INSTANCE_ID, check_snapshot, header
from ..kernel.values import decode

SCHEMA = 62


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


class FileTransaction:
    def __init__(self, path, snapshot, requests):
        self.path = path
        self.snapshot = snapshot
        self.requests = requests

    def receipt(self, request_id):
        if request_id in self.requests and self.requests[request_id] is None:
            raise InvalidState(f"invalid receipt: {request_id}")
        return self.requests.get(request_id)

    def commit(self, request_id, receipt):
        if request_id is not None:
            self.requests[request_id] = receipt
        write_json(self.path, {"schema_version": SCHEMA, **self.snapshot, "requests": self.requests})


class FileStorage:
    def __init__(self, root, timeout_ms):
        self.root = root
        self.timeout_ms = timeout_ms

    def _directory(self, instance_id):
        directory = self.root / instance_id
        paths = (directory, directory / "instance.json", directory / "instance.lock")
        if any(path.is_symlink() for path in paths):
            raise InvalidState("invalid instance path")
        return directory

    def create(self, snapshot):
        directory = self._directory(snapshot["id"])
        directory.mkdir(parents=True, mode=0o700)
        path = directory / "instance.json"
        try:
            (directory / "instance.lock").touch(mode=0o600, exist_ok=False)
            FileTransaction(path, snapshot, {}).commit(None, None)
            sync_directory(self.root)
        except BaseException:
            if not path.exists():
                shutil.rmtree(directory, ignore_errors=True)
            raise

    def instances(self):
        return [
            header(self.read(path.name))
            for path in sorted(self.root.glob("i-*"))
            if INSTANCE_ID.fullmatch(path.name) and (path / "instance.json").is_file()
        ]

    def _load(self, instance_id, directory):
        path = directory / "instance.json"
        try:
            data = decode(path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as error:
            raise InvalidState(f"cannot read instance {instance_id}: {error}") from error
        schema = data.pop("schema_version", None) if isinstance(data, dict) else None
        if type(schema) is not int or schema != SCHEMA:
            raise InvalidState("unsupported instance schema", code="storage.version", expected=SCHEMA, actual=schema)
        requests = data.pop("requests", None)
        if not isinstance(requests, dict):
            raise InvalidState(f"invalid instance receipts: {instance_id}")
        check_snapshot(data, instance_id)
        return FileTransaction(path, data, requests)

    def read(self, instance_id):
        return self._load(instance_id, self._directory(instance_id)).snapshot

    def _acquire(self, lock):
        deadline = time.monotonic() + self.timeout_ms / 1000
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except BlockingIOError as error:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise StorageBusy(f"file lock timeout: {lock.name}") from error
                time.sleep(min(remaining, 0.005))

    @contextmanager
    def transaction(self, instance_id):
        directory = self._directory(instance_id)
        with (directory / "instance.lock").open("rb") as lock:
            self._acquire(lock)
            for tmp in directory.glob(".instance.json.????????"):
                tmp.unlink(missing_ok=True)
            # Another writer may have replaced the snapshot while we waited.
            yield self._load(instance_id, directory)
