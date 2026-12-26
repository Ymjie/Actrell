import unittest
from tempfile import TemporaryDirectory

from actrell import InvalidState, RevisionConflict, Runtime
from actrell.kernel.ledger import Ledger, memory
from actrell.kernel.storage import new_snapshot
from actrell.kernel.work import form


class LedgerTests(unittest.TestCase):
    def test_partitions_on_disk(self):
        for backend in ("file", "sqlite"):
            with self.subTest(backend=backend), TemporaryDirectory() as root:
                store = Runtime(root, config={"storage": {"backend": backend}})._storage
                data = new_snapshot({"name": "fixture", "version": "1"}, {})
                key = data["id"]
                store.create(data)
                with store.transaction(key) as transaction:
                    ledger = Ledger(transaction.snapshot)
                    work = ledger.create("检验")
                    ledger.ready(work, {"answer": form({}, "提交")})
                    first = ledger.claim()[0]["claim"]
                    ledger.control(work, "release", None)
                    with self.assertRaises(InvalidState):
                        ledger.find(first)
                    second = ledger.claim()[0]["claim"]
                    self.assertNotEqual(first, second)
                    ledger.record(work, "answer", {"list": [1]}, None)
                    ledger.move(work, "done")
                    transaction.snapshot["revision"] += 1
                    transaction.commit(None, None)
                with store.transaction(key) as tx:
                    entry = memory(tx.snapshot, None, "first")
                    tx.commit(None, None)
                mid = entry["memory_id"]
                with self.assertRaises(RevisionConflict), store.transaction(key) as tx:
                    memory(tx.snapshot, mid, "new", 1)
                    memory(tx.snapshot, mid, "conflict", 1)
                read = store.read(key)
                self.assertEqual(read["revision"], 2)
                self.assertEqual(memory(read, mid), entry)
                self.assertEqual(read["works"]["W1"]["results"], ["R1"])
                self.assertEqual(read["results"]["R1"]["values"], {"list": [1]})
