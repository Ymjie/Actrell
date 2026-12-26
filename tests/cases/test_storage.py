"""An independent backend using only the public Python storage contract."""

import unittest
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime, Storage, Transaction

from . import counter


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


class InjectedStorageTests(unittest.TestCase):
    def test_share_storage_without_files(self):
        with TemporaryDirectory() as root:
            storage = MemoryStorage()
            runtime = Runtime(root, storage=storage)
            runtime.register(counter)
            item = runtime.activate("counter")
            item.state["value"] = 10
            item.propose({"objective": "count"}, options=ExecutionOptions(check=True))
            self.assertEqual(item.state, {"value": 0})
            options = ExecutionOptions(request_id="one", expected_revision=1)
            item.propose({"objective": "count"}, options=options)
            other = Runtime(root, storage=storage)
            other.register(counter)
            self.assertEqual(other.instances()[0]["revision"], 2)
            reopened = other.open(item.id)
            self.assertTrue(reopened.propose({"objective": "count"}, options=options)["reused"])
            self.assertEqual(len(reopened.context()["active"]), 1)
            with self.assertRaises(InvalidRequest):
                other.open("bad")
            storage.records[item.id][0]["revision"] = False
            with self.assertRaises(InvalidState):
                reopened.context()
            self.assertEqual(list(Path(root).iterdir()), [])
