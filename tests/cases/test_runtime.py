import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from actrell import (
    DeclarationError,
    ExecutionOptions,
    InvalidRequest,
    InvalidState,
    RequestConflict,
    RevisionConflict,
    Runtime,
    StorageBusy,
    action,
    collect,
)

from . import counter


class RuntimeContract:
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runtime = Runtime(self.root, config={"storage": {"backend": self.backend}})
        self.runtime.register(counter)
        self.instance = self.runtime.activate("counter", {"value": 10})

    def test_discover_run_reopen(self):
        runtime = self.runtime
        self.assertIn("counter", [item["name"] for item in runtime.architectures()])
        self.assertEqual(runtime.describe("counter")["inputs"]["value"]["default"], 0)
        instance = self.instance
        self.assertEqual(instance.context()["context"], {"value": 10})
        self.assertEqual(instance.describe("increment")["description"], "增加计数。")
        self.assertEqual(set(instance.describe()["actions"]), {"read", "increment"})
        self.assertEqual(instance.execute("increment", {"amount": 5})["result"], 15)
        runtime.activate("counter")
        self.assertEqual(len(runtime.instances()), 2)
        reopened = Runtime(self.root)
        reopened.register(counter)
        self.assertEqual(reopened.open(instance.id).execute("read")["result"], 15)
        self.assertEqual(reopened.config["storage"]["resolved_backend"], self.backend)

    def test_lock_timeout_and_readers(self):
        other = Runtime(self.root, config={"storage": {"timeout_ms": 0}})
        other.register(counter)
        handle = other.open(self.instance.id)
        with self.runtime._storage.transaction(self.instance.id):
            self.assertEqual(handle.state, {"value": 10})
            self.assertTrue(handle.execute("increment", options=ExecutionOptions(check=True))["changed"])
            with self.assertRaises(StorageBusy):
                handle.execute("increment")
        self.assertEqual(handle.execute("increment")["result"], 11)

    def test_bad_parameters_and_isolation(self):
        self.instance.state["value"] = 45
        self.instance.describe("increment")["params"]["amount"]["default"] = 50
        for args in ({"unknown": 5}, {"amount": True}, {"amount": "2"}, [], {"amount": float("nan")}):
            with self.subTest(args=args), self.assertRaises(InvalidRequest):
                self.instance.execute("increment", args)
        self.assertEqual(self.instance.execute("increment")["result"], 11)
        with self.assertRaises(InvalidRequest):
            self.runtime.open("../counter")
        with self.assertRaises(DeclarationError):
            self.runtime.register(counter)

    def test_noop_preview_replay_and_conflicts(self):
        execute = self.instance.execute
        self.assertEqual(execute("increment", {"amount": 0})["revision"], 1)
        preview = execute("increment", options=ExecutionOptions(request_id="a", check=True))
        self.assertTrue(preview["changed"])
        self.assertEqual(self.instance.state["value"], 10)
        options = ExecutionOptions(request_id="a", expected_revision=1)
        self.assertFalse(execute("increment", options=options)["reused"])
        execute("increment")
        replay = execute("increment", {"amount": 1}, options=options)
        self.assertEqual((replay["revision"], replay["result"], replay["reused"]), (2, 11, True))
        with self.assertRaises(RequestConflict):
            execute("increment", {"amount": 2}, options=options)
        with self.assertRaises(RevisionConflict):
            execute("increment", options=ExecutionOptions(expected_revision=1))
        self.assertEqual(self.instance.state["value"], 12)

    def test_threaded_counter_and_duplicate_call(self):
        def increase(key):
            options = ExecutionOptions(request_id=key)
            return self.instance.execute("increment", options=options)

        with ThreadPoolExecutor(5) as pool:
            results = list(pool.map(increase, ["same"] * 5 + [str(n) for n in range(8)]))
        self.assertEqual(sum(row["reused"] for row in results), 4)
        self.assertEqual(self.instance.state["value"], 19)

    def test_list_state_and_rollback(self):
        @action(read_only=True)
        def invalid_read(state):
            state.append(2)

        @action
        def append(state, items: list[int]):
            state.extend(items)
            if 5 in items:
                return object()
            if 7 in items:
                raise ValueError("oops")
            return state

        definition = SimpleNamespace(name="list", version="1", description="append",
                                     actions=(invalid_read, append), initial_state=list_init,
                                     validate=lambda state: 0 not in state)
        self.runtime.register(definition)
        instance = self.runtime.activate("list")
        self.assertEqual(instance.execute("append", {"items": [1]})["result"], [1])
        with self.assertRaises(InvalidState):
            instance.execute("invalid_read")
        for items in ([5], [7], [0], [True]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                instance.execute("append", {"items": items}, options=ExecutionOptions(request_id="retry"))
        self.assertEqual(instance.state, [1])
        self.assertEqual(instance.context()["revision"], 2)
        self.assertEqual(instance.execute("append", {"items": [3]},
                                          options=ExecutionOptions(request_id="retry"))["result"], [1, 3])

    def test_version_binding(self):
        runtime = Runtime(self.root)
        runtime.register(SimpleNamespace(name="counter", version="2", description="v2",
                                         initial_state=counter.initial_state, actions=collect(counter)))
        with self.assertRaisesRegex(InvalidState, "version 1.0"):
            runtime.open(self.instance.id)

    def test_predicates_and_metadata_are_queries(self):
        def mutate(state):
            state["value"] = 200
            return True

        @action(available=mutate)
        def change(state):
            state["value"] += 1

        definition = SimpleNamespace(name="unsafe", version="1", description="mutation check",
                                     initial_state=counter.initial_state, actions=(change,), context=mutate)
        self.runtime.register(definition)
        instance = self.runtime.activate("unsafe")
        for query in (instance.context, instance.describe, lambda: instance.execute("change")):
            with self.assertRaises(InvalidState):
                query()
        self.assertEqual(instance.state, {"value": 0})

    def test_json_type_changes_and_noop_receipts(self):
        @action
        def replace(state, value):
            state["value"] = value
            return value

        self.runtime.register(SimpleNamespace(name="cell", version="1", description="arbitrary JSON",
                                              initial_state=counter.initial_state, actions=(replace,)))
        instance = self.runtime.activate("cell")
        key = ExecutionOptions(request_id="noop")
        self.assertEqual(instance.execute("replace", {"value": 0}, options=key)["revision"], 1)
        self.assertEqual(instance.execute("replace", {"value": False})["revision"], 2)
        self.assertTrue(instance.execute("replace", {"value": 0}, options=key)["reused"])
        self.assertIs(instance.state["value"], False)
        with self.assertRaises(RequestConflict):
            instance.execute("replace", {"value": False}, options=key)


class RuntimeTests(RuntimeContract, unittest.TestCase):
    backend = "file"

    def test_file_layout(self):
        self.instance.execute("increment", {"amount": 5})
        path = self.root / ".actrell/instances" / self.instance.id
        self.assertEqual({p.name for p in path.iterdir()}, {"instance.json", "instance.lock"})
        data = json.loads((path / "instance.json").read_text())
        self.assertEqual(data, {"id": self.instance.id, "schema_version": 2, "revision": 2,
                                "works": {}, "results": {}, "memories": {}, "events": [], "sealed": None,
                                "architecture": {"name": "counter", "version": "1.0"},
                                "state": {"value": 15}, "requests": {}})


class SQLiteRuntimeTests(RuntimeContract, unittest.TestCase):
    backend = "sqlite"


def list_init():
    return []
