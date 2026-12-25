"""Exercise the on-disk commit point in separate Python processes."""

import json
import multiprocessing
import os
import unittest
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from trellis import ExecutionOptions, InvalidState, RevisionConflict, Runtime

from . import counter


def open_counter(root, key):
    runtime = Runtime(root)
    runtime.register(counter)
    return runtime.open(key)


def interrupt(root, key, after_replace):
    instance = open_counter(root, key)
    replace = os.replace

    def stop(source, target):
        if after_replace:
            replace(source, target)
        os._exit(71)

    os.replace = stop
    instance.execute("increment", options=ExecutionOptions(request_id="one"))


def interrupt_sqlite(root, key, after_commit):
    import sqlite3

    class InterruptConnection(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql == "COMMIT":
                if after_commit:
                    super().execute(sql, *args)
                os._exit(71)
            return super().execute(sql, *args)

    instance = open_counter(root, key)
    connect = sqlite3.connect
    sqlite3.connect = lambda *args, **kwargs: connect(*args, factory=InterruptConnection, **kwargs)
    instance.execute("increment", options=ExecutionOptions(request_id="one"))


def create_sqlite(root):
    runtime = Runtime(root, config={"storage": {"backend": "sqlite"}})
    runtime.register(counter)
    return runtime.activate("counter").id


def race(root, key, request_id):
    instance = open_counter(root, key)
    try:
        return instance.execute("increment", options=ExecutionOptions(request_id=request_id, expected_revision=1))
    except RevisionConflict:
        return None


class Transactions(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runtime = Runtime(self.root)
        self.runtime.register(counter)
        self.ctx = multiprocessing.get_context("spawn")

    def test_interruption_on_each_side_of_commit(self):
        for backend, target in (("file", interrupt), ("sqlite", interrupt_sqlite)):
            root = self.root / backend
            runtime = Runtime(root, config={"storage": {"backend": backend}})
            runtime.register(counter)
            self.check_interruption(runtime, target)

    def check_interruption(self, runtime, target):
        for after in (False, True):
            with self.subTest(after=after, target=target):
                key = runtime.activate("counter").id
                process = self.ctx.Process(target=target, args=(runtime.root, key, after))
                process.start()
                process.join(10)
                if process.is_alive():
                    process.kill()
                    process.join()
                self.assertEqual(process.exitcode, 71)
                instance = open_counter(runtime.root, key)
                self.assertEqual(instance.state["value"], int(after))
                response = instance.execute("increment", options=ExecutionOptions(request_id="one"))
                self.assertEqual(response["reused"], after)
                self.assertEqual((response["revision"], response["result"]), (2, 1))
                if target is interrupt:
                    directory = runtime.root / ".trellis/instances" / key
                    self.assertEqual({p.name for p in directory.iterdir()}, {"instance.json", "instance.lock"})

    def test_concurrent_sqlite_creation(self):
        with ProcessPoolExecutor(4, mp_context=self.ctx) as processes, ThreadPoolExecutor(8) as threads:
            for pool in (threads, processes):
                root = self.root / type(pool).__name__
                ids = list(pool.map(create_sqlite, [root] * 8))
                self.assertEqual([row["instance_id"] for row in Runtime(root).instances()], sorted(ids))

    def test_concurrent_revision_and_replay(self):
        with ProcessPoolExecutor(3, mp_context=self.ctx) as pool:
            for backend in ("file", "sqlite"):
                root = self.root / backend
                runtime = Runtime(root, config={"storage": {"backend": backend}})
                runtime.register(counter)
                for duplicate in (False, True):
                    key = runtime.activate("counter").id
                    futures = [pool.submit(race, root, key, "same" if duplicate else str(i)) for i in range(3)]
                    responses = [f.result() for f in futures]
                    self.assertEqual(responses.count(None), 0 if duplicate else 2)
                    self.assertEqual(sum(r["reused"] for r in responses if r), 2 if duplicate else 0)
                    self.assertEqual(runtime.open(key).state, {"value": 1})

    def test_legacy_directory_and_bad_snapshots(self):
        legacy = self.root / ".trellis/work/old/work.json"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("original data")
        key = self.runtime.activate("counter").id
        self.assertEqual([i["instance_id"] for i in self.runtime.instances()], [key])
        self.assertEqual(legacy.read_text(), "original data")
        path = self.root / ".trellis/instances" / key / "instance.json"
        data = json.loads(path.read_text())
        for change in ({"schema_version": 2}, {"revision": True}, {"id": "invalid"}, {"state": float("inf")}):
            path.write_text(json.dumps({**data, **change}))
            with self.assertRaises(InvalidState):
                self.runtime.open(key)
        path.write_text('{"id":1,"id":2}')
        with self.assertRaisesRegex(InvalidState, "duplicate"):
            self.runtime.open(key)
