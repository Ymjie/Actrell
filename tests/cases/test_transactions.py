"""Exercise the on-disk commit point in separate Python processes."""

import json
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from actrell import ExecutionOptions, InvalidState, RevisionConflict, Runtime

from . import IsolatedHome, review_fixture

BASIC = {"goal": "交付"}


def setup(runtime):
    directory = runtime.catalog.roots["user"] / "counter"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "ARCHITECTURE.md").write_text("交付")
    key = review_fixture(runtime, "counter", BASIC)
    runtime.definitions("counter", select=key)


def activate(runtime):
    version = runtime.architectures("counter")["version"]
    return runtime.open(runtime.start("counter", {}, version=version)["instance_id"])


def open_counter(root, key):
    runtime = Runtime(root)
    return runtime.open(key)


def interrupt(root, key, view_id, after_replace):
    instance = open_counter(root, key)
    replace = os.replace

    def stop(source, target):
        if after_replace:
            replace(source, target)
        os._exit(71)

    os.replace = stop
    instance.act("record", {"name": "count", "value": 1}, options=ExecutionOptions(view_id=view_id))


def interrupt_sqlite(root, key, view_id, after_commit):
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
    instance.act("record", {"name": "count", "value": 1}, options=ExecutionOptions(view_id=view_id))


def create_sqlite(root):
    runtime = Runtime(root, config={"storage": {"backend": "sqlite"}})
    return activate(runtime).id


def race(root, key, view_id):
    instance = open_counter(root, key)
    try:
        return instance.act("record", {"name": "count", "value": 1}, options=ExecutionOptions(view_id=view_id, expected_revision=1))
    except RevisionConflict:
        return None


class Transactions(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runtime = Runtime(self.root)
        setup(self.runtime)
        self.ctx = multiprocessing.get_context("spawn")

    def test_interruption_on_each_side_of_commit(self):
        for backend, target in (("file", interrupt), ("sqlite", interrupt_sqlite)):
            root = self.root / backend
            runtime = Runtime(root, config={"storage": {"backend": backend}})
            setup(runtime)
            self.check_interruption(runtime, target)

    def check_interruption(self, runtime, target):
        for after in (False, True):
            with self.subTest(after=after, target=target):
                key = activate(runtime).id
                view_id = runtime.read(key)["view_id"]
                process = self.ctx.Process(target=target, args=(runtime.root, key, view_id, after))
                process.start()
                process.join(10)
                if process.is_alive():
                    process.kill()
                    process.join()
                self.assertEqual(process.exitcode, 71)
                instance = open_counter(runtime.root, key)
                self.assertEqual(len(instance.read().get("records", {})), int(after))
                response = instance.act("record", {"name": "count", "value": 1}, options=ExecutionOptions(view_id=view_id))
                self.assertEqual(response.get("reused", False), after)
                self.assertEqual((response["revision"], response["result"]["name"]), (2, "count"))
                if target is interrupt:
                    directory = runtime.root / ".actrell/v9.5/instances" / key
                    self.assertEqual({p.name for p in directory.iterdir()}, {"instance.json", "instance.lock"})

    def test_concurrent_sqlite_creation(self):
        with ProcessPoolExecutor(4, mp_context=self.ctx) as processes, ThreadPoolExecutor(8) as threads:
            for pool in (threads, processes):
                root = self.root / type(pool).__name__
                setup(Runtime(root))
                ids = list(pool.map(create_sqlite, [root] * 8))
                self.assertEqual([row["instance_id"] for row in Runtime(root).instances()], sorted(ids))

    def test_concurrent_revision_and_replay(self):
        with ProcessPoolExecutor(3, mp_context=self.ctx) as pool:
            for backend in ("file", "sqlite"):
                root = self.root / backend
                runtime = Runtime(root, config={"storage": {"backend": backend}})
                setup(runtime)
                for duplicate in (False, True):
                    key = activate(runtime).id
                    views = [runtime.read(key)["view_id"] for _ in range(3)]
                    self.assertEqual(len(set(views)), 3)
                    futures = [pool.submit(race, root, key, views[0] if duplicate else view) for view in views]
                    responses = [f.result() for f in futures]
                    self.assertEqual(responses.count(None), 0 if duplicate else 2)
                    self.assertEqual(sum(r.get("reused", False) for r in responses if r), 2 if duplicate else 0)
                    self.assertEqual(len(runtime.open(key).read().get("records", {})), 1)

    def test_bad_snapshots(self):
        key = activate(self.runtime).id
        self.assertEqual([i["instance_id"] for i in self.runtime.instances()], [key])
        path = self.root / ".actrell/v9.5/instances" / key / "instance.json"
        data = json.loads(path.read_text())
        for change in ({"schema_version": 1}, {"revision": True}, {"id": "invalid"}, {"state": float("inf")}):
            path.write_text(json.dumps({**data, **change}))
            with self.assertRaises(InvalidState):
                self.runtime.open(key)
        path.write_text('{"id":1,"id":2}')
        with self.assertRaisesRegex(InvalidState, "duplicate"):
            self.runtime.open(key)
