"""An independent backend using only the public Python storage contract."""

from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock

from actrell import (
    ExecutionOptions,
    InvalidRequest,
    InvalidState,
    Runtime,
    Storage,
    Transaction,
)

from . import IsolatedHome
from .test_transactions import activate, setup


class MemoryTransaction(Transaction):
    def __init__(self, records, key):
        self.records = records
        self.snapshot, self.receipts = deepcopy(records[key])

    def receipt(self, request_id):
        return self.receipts.get(request_id)

    def commit(self, request_id, receipt):
        if request_id is not None:
            self.receipts[request_id] = receipt
        self.records[self.snapshot["id"]] = deepcopy((self.snapshot, self.receipts))


class MemoryStorage(Storage):
    def __init__(self):
        self.records = {}
        self.lock = RLock()

    def create(self, snapshot):
        with self.lock:
            if snapshot["id"] in self.records:
                raise InvalidState("duplicate instance")
            self.records[snapshot["id"]] = (deepcopy(snapshot), {})

    def instances(self):
        with self.lock:
            return [{"instance_id": key, "architecture": deepcopy(data["architecture"]),
                     "revision": data["revision"]} for key, (data, _) in sorted(self.records.items())]

    def read(self, instance_id):
        with self.lock:
            return deepcopy(self.records[instance_id][0])

    @contextmanager
    def transaction(self, instance_id):
        with self.lock:
            yield MemoryTransaction(self.records, instance_id)


class InjectedStorageTests(IsolatedHome):
    def test_shared_storage_for_instance_data(self):
        with TemporaryDirectory() as root:
            storage = MemoryStorage()
            runtime = Runtime(root, storage=storage)
            setup(runtime)
            item = activate(runtime)
            item.read("inputs")["detail"]["value"] = 10
            item.act("record", {"name": "count", "value": 1}, options=ExecutionOptions(check=True))
            self.assertNotIn("value", item.read("inputs")["detail"])
            self.assertEqual(item.read("records")["detail"]["total"], 0)
            options = ExecutionOptions(request_id="one", expected_revision=1)
            item.act("record", {"name": "count", "value": 1}, options=options)
            other = Runtime(root, storage=storage)
            self.assertEqual(other.instances()[0]["revision"], 2)
            reopened = other.open(item.id)
            self.assertTrue(reopened.act("record", {"name": "count", "value": 1}, options=options)["reused"])
            self.assertEqual(len(reopened.read()["records"]), 1)
            with self.assertRaises(InvalidRequest):
                other.open("bad")
            storage.records[item.id][0]["revision"] = False
            with self.assertRaises(InvalidState):
                reopened.read()
            self.assertFalse((Path(root) / ".actrell/v8/instances").exists())
