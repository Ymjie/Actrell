import unittest
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from actrell import (DeclarationError, ExecutionOptions, InvalidRequest, InvalidState,
                     RequestConflict, RevisionConflict, Runtime, StorageBusy, action)
from . import counter


class RuntimeContract:
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runtime = Runtime(tmp.name, config={"storage": {"backend": self.backend}})
        self.runtime.register(counter)
        self.instance = self.runtime.activate("counter", {"value": 10})

    def take(self):
        self.instance.advance()
        return self.instance.claim()["works"][0]["claim"]

    def test_discover_run_reopen(self):
        self.assertNotIn("actions", self.runtime.describe("counter"))
        self.assertEqual(self.runtime.describe("counter")["inputs"]["value"]["default"], 0)
        self.assertFalse(hasattr(self.instance, "execute"))
        self.instance.state["value"] = 1
        token = self.take()
        for args in ({"extra": 2}, {"amount": True}, {"amount": "2"}, [], {"amount": float("nan")}):
            with self.assertRaises(InvalidRequest):
                self.instance.submit(token, args)
        self.assertEqual(self.instance.submit(token, {"amount": 5})["output"], 15)
        self.assertEqual(self.runtime.open(self.instance.id).context()["context"]["value"], 15)
        with self.assertRaises(DeclarationError):
            self.runtime.register(counter)

    def test_lock_timeout_and_readers(self):
        other = Runtime(self.runtime.root, config={"storage": {"timeout_ms": 0}})
        other.register(counter)
        handle = other.open(self.instance.id)
        token = self.take()
        with self.runtime._storage.transaction(self.instance.id):
            self.assertEqual(handle.state["value"], 10)
            self.assertTrue(handle.submit(token, options=ExecutionOptions(check=True))["changed"])
            with self.assertRaises(StorageBusy):
                handle.submit(token)
        self.assertEqual(handle.submit(token)["output"], 11)

    def test_noop_preview_replay_and_conflicts(self):
        token = self.take()
        item = self.instance
        self.assertEqual(item.advance()["revision"], 3)
        self.assertTrue(item.submit(token, options=ExecutionOptions(check=True))["changed"])
        options = ExecutionOptions(request_id="once", expected_revision=3)
        self.assertFalse(item.submit(token, options=options)["reused"])
        item.advance()
        replay = item.submit(token, {"amount": 1}, options=options)
        self.assertEqual((replay["revision"], replay["output"], replay["reused"]), (4, 11, True))
        with self.assertRaises(RequestConflict):
            item.submit(token, {"amount": 2}, options=options)
        with self.assertRaises(RevisionConflict):
            item.claim(options=ExecutionOptions(expected_revision=3))

    def test_threaded_claim_and_release(self):
        item = self.instance
        item.advance()
        with ThreadPoolExecutor(4) as pool:
            responses = list(pool.map(lambda _: item.claim()["works"], range(5)))
        self.assertEqual(sum(map(len, responses)), 1)
        claim = item.context("W1")["work"]["claim"]
        item.submit(claim, control="block", reason="pending")
        self.assertEqual(item.advance()["status"], "blocked")
        with self.assertRaises(InvalidState):
            item.submit(claim)
        item.submit(claim, control="resume")
        item.submit(claim, control="release")
        self.assertNotEqual(self.take(), claim)
        with self.assertRaises(InvalidState):
            item.submit(claim)

    def test_dynamic_role_review_and_memory(self):
        def receive(state, work, result):
            state.append(result["result_id"])

        self.runtime.register(SimpleNamespace(name="free", version="1", description="free",
            initial_state=lambda: [], receive=receive, proposals=lambda s: {"open": {}},
            completion=lambda s: {"refs": s} if s else None))
        item = self.runtime.activate("free")
        before = item.context()
        saved = item.memory(content="已完成")["memory"]
        item.memory(content="other")
        self.assertEqual(item.context(), before)
        with self.assertRaises(RevisionConflict):
            item.memory(saved["memory_id"], content="", version=0)
        item.memory(saved["memory_id"], content="", version=1)
        item.propose({"objective": "整理", "submission": {"rows": {"type": "array"}}, "review": True})
        item.advance()
        work = item.claim()["works"][0]
        item.submit(work["claim"], {"rows": [1]}, by="A")
        self.assertEqual(item.state, [])
        review = item.claim()["works"][0]
        data = {"verdict": "pass", "basis": "核实"}
        with self.assertRaises(InvalidRequest):
            item.submit(review["claim"], data, by="A")
        item.submit(review["claim"], data, by="B")
        self.assertEqual(item.state, ["R1"])
        self.assertTrue(item.advance(options=ExecutionOptions(check=True))["would_complete"])
        self.assertNotEqual(item.context()["status"], "sealed")
        self.assertTrue(item.advance()["completed"])
        self.assertFalse(item.advance()["advanced"])
        with self.assertRaises(InvalidState):
            item.memory(content="late")

    def test_predicate_and_validator_rollback(self):
        @action
        def change(state, value: int):
            state.append(value)
            if value == 5:
                return object()

        def change_query(state):
            state.append(1)

        self.runtime.register(SimpleNamespace(name="list", version="1", description="append",
            initial_state=lambda: [], actions=(change,), validate=lambda s: 0 not in s, context=change_query,
            advance=lambda state, flow: flow.offer("slot", "测试", flow.forms("change"))))
        item = self.runtime.activate("list")
        with self.assertRaises(InvalidState):
            item.context()
        self.assertEqual(item.state, [])
        with self.assertRaises(InvalidState):
            item.advance()
        self.assertEqual(self.runtime.open(item.id).state, [])
        self.runtime.register(SimpleNamespace(name="valid", version="1", description="append",
            initial_state=lambda: [], actions=(change,), validate=lambda s: 0 not in s,
            advance=lambda state, flow: flow.offer("slot", "测试", flow.forms("change"))))
        work = self.runtime.activate("valid")
        work.advance()
        token = work.claim()["works"][0]["claim"]
        for value in (0, 5):
            with self.assertRaises(ValueError):
                work.submit(token, {"value": value})
            self.assertEqual(work.state, [])
        work.submit(token, {"value": 8})
        self.assertEqual(work.state, [8])

    def test_version_binding(self):
        runtime = Runtime(self.runtime.root)
        runtime.register(SimpleNamespace(name="counter", version="2", description="v2",
                                         initial_state=counter.initial_state, advance=counter.advance))
        with self.assertRaisesRegex(InvalidState, "version 1.0"):
            runtime.open(self.instance.id)


class RuntimeTests(RuntimeContract, unittest.TestCase):
    backend = "file"


class SQLiteRuntimeTests(RuntimeContract, unittest.TestCase):
    backend = "sqlite"
