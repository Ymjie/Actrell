"""Declared transitions and architecture code share one request boundary."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest.mock import patch

from actrell import DeclarationError, InvalidRequest, InvalidState, Runtime

from . import IsolatedHome, review_fixture

FLOW = {
    "initial": "review",
    "states": {
        "review": {"actions": {"approve": {"to": "approved"}, "return": {"to": "review"}}},
        "approved": {"actions": {"pay": {"to": "paid", "fields": {
            "amount": {"type": "integer", "minimum": 1},
            "currency": {"enum": ["CNY"], "default": "CNY"},
        }}}},
        "paid": {"can_finish": True},
    },
}
DEFINITION = {"goal": "审核付款", "records": False, "flow": FLOW}
PROGRAM = """
from actrell import InvalidRequest

def act(ctx):
    ctx.state["previous"] = ctx.phase
    if ctx.action == "pay":
        if ctx.values["amount"] != sum(ctx.inputs["lines"]):
            raise InvalidRequest("明细合计不符", field="amount")
        ctx.state["paid"] = ctx.values["amount"]
    return {"accepted_phase": ctx.phase}

def observe(ctx):
    result = {"previous": ctx.state.get("previous")}
    if ctx.phase == "review":
        result["actions"] = {"approve": {}}
    return result

def evaluate(ctx):
    if ctx.action == "finish" and ctx.values["result"] != ctx.state["paid"]:
        return ["请核对实付金额"]
    return []
"""


class FlowTests(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.source = self.library / "bill"
        self.source.mkdir(parents=True)
        (self.source / "ARCHITECTURE.md").write_text("审核付款")
        self.project = self.home / "project"

    def runtimes(self, program=None):
        if program:
            (self.source / "architecture.py").write_text(program)
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.project / backend, config={"storage": {"backend": backend}})
            version = runtime.architectures("bill")["version"]
            if program:
                runtime.trust("bill", version=version)
            yield runtime, version

    def test_invalid_graph_and_fields(self):
        runtime, version = next(self.runtimes())
        for change in ({"initial": "unknown"}, {"states": {"review": {}}},
                       {"states": {"review": {"actions": {"go": {"to": "missing"}}}}},
                       {"states": {"review": {"actions": {"finish": {"to": "review"}}}}},
                       {"states": {"review": {"actions": {"go": {"to": "review", "fields": {"x": []}}}}}},
                       {"states": {**FLOW["states"], "extra": {"can_finish": True}}}):
            with self.subTest(change=change), self.assertRaises(InvalidRequest):
                runtime.compile("bill", version=version, definition={"goal": "g", "flow": {**FLOW, **change}})
        self.assertEqual(runtime.definitions("bill")["candidates"], [])

    def test_declarative_only(self):
        for runtime, _version in self.runtimes():
            key = review_fixture(runtime, "bill", DEFINITION)
            runtime.definitions("bill", select=key)
            start = runtime.start("bill", {})
            self.assertEqual(start["phase"], "review")
            self.assertEqual(set(start["actions"]), {"approve", "return"})
            instance = start["instance_id"]
            for action in ("finish", "pay"):
                with self.assertRaises(InvalidRequest):
                    runtime.act(instance, action, {})
            runtime.act(instance, "return")
            view = runtime.act(instance, "approve")
            self.assertEqual(view["phase"], "approved")
            self.assertIn("amount", view["actions"]["pay"]["fields"])
            with self.assertRaises(InvalidRequest):
                runtime.act(instance, "pay", {"amount": "42"})
            payment = {"amount": 42}
            preview = runtime.act(instance, "pay", payment, check=True)
            self.assertEqual(preview["would_phase"], "paid")
            self.assertEqual(runtime.read(instance)["revision"], 3)
            receipt = runtime.act(instance, "pay", payment, request_id="one")
            self.assertEqual(set(receipt["actions"]), {"finish"})
            runtime = Runtime(runtime.root)
            history = runtime.read(instance, "events", since=3)["detail"]["items"]
            self.assertEqual(history["4"]["values"], {"amount": 42, "currency": "CNY"})
            self.assertEqual(history["4"]["from"], "approved")
            self.assertEqual(history["4"]["to"], "paid")
            self.assertTrue(runtime.act(instance, "pay", payment, request_id="one")["reused"])
            self.assertTrue(runtime.act(instance, "finish", {"result": "ok"}, view_id=runtime.read(instance)["view_id"])["completed"])

    def test_mixed_flow_rollback_and_finish(self):
        for runtime, version in self.runtimes(PROGRAM):
            key = review_fixture(runtime, "bill", DEFINITION, {"lines": [13, 29]})
            start = runtime.start("bill", {"lines": [13, 29]}, definition_id=key, version=version)
            instance = start["instance_id"]
            self.assertEqual(set(start["actions"]), {"approve"})
            with self.assertRaises(InvalidRequest):
                runtime.act(instance, "return")
            runtime.act(instance, "approve")
            before = runtime.read(instance)
            self.assertEqual(before["observation"]["previous"], "review")
            with self.assertRaises(InvalidRequest) as failure:
                runtime.act(instance, "pay", {"amount": 41})
            self.assertIn("amount", failure.exception.violation["parameters"]["need"])
            self.assertEqual(runtime.read(instance), before)
            paid = runtime.act(instance, "pay", {"amount": 42})
            self.assertEqual(paid["result"]["accepted_phase"], "approved")
            self.assertEqual(paid["phase"], "paid")
            with self.assertRaises(InvalidRequest):
                runtime.act(instance, "finish", {"result": 41}, view_id=runtime.read(instance)["view_id"])
            self.assertTrue(runtime.act(instance, "finish", {"result": 42}, view_id=runtime.read(instance)["view_id"])["completed"])

    def test_long_running_recovery_and_concurrency(self):
        definition = deepcopy(DEFINITION)
        definition["flow"]["states"]["paid"]["actions"] = {"next": {"to": "review"}}
        for runtime, version in self.runtimes(PROGRAM):
            key = review_fixture(runtime, "bill", definition, {"lines": [30, 12]})
            instance = runtime.start("bill", {"lines": [30, 12]}, definition_id=key, version=version)["instance_id"]
            runtime.act(instance, "approve")
            backend = runtime.configuration()["storage"]["backend"]
            transaction = {"file": "actrell.storage.file.FileTransaction",
                           "sqlite": "actrell.storage.sqlite.SQLiteTransaction"}[backend]
            with patch(transaction + ".commit", side_effect=OSError("interrupt")), self.assertRaises(OSError):
                runtime.act(instance, "pay", {"amount": 42}, request_id="first")
            resumed = Runtime(runtime.root)
            self.assertEqual(resumed.read(instance)["interrupted"], "pay")
            first = resumed.act(instance, "retry")
            self.assertEqual((first["phase"], first["request_id"], first["revision"]), ("paid", "first", 3))
            self.assertEqual(set(first["actions"]), {"next", "finish"})
            resumed.act(instance, "next")
            resumed.act(instance, "approve")
            with ThreadPoolExecutor(3) as writers:
                payments = [writers.submit(resumed.act, instance, "pay", {"amount": 42}, request_id="second")
                            for _ in range(3)]
                self.assertEqual(sum(payment.result()["reused"] for payment in payments), 2)
            self.assertTrue(resumed.act(instance, "finish", {"result": 42}, view_id=resumed.read(instance)["view_id"])["completed"])
            events = resumed.read(instance, "events")["detail"]["items"]
            self.assertEqual([rev for rev, row in events.items() if row["action"] == "pay"], ["3", "6"])
            self.assertEqual(events["3"]["result"], first["result"])
            with self.assertRaises(InvalidState):
                resumed.act(instance, "next")

    def test_observer_cannot_expand_flow_or_enable_finish(self):
        for runtime, version in self.runtimes('def observe(ctx): return {"actions": {"pay": {}}}'):
            key = runtime.compile("bill", definition=DEFINITION, version=version)["definition_id"]
            with self.assertRaises(DeclarationError):
                runtime.start("bill", {}, definition_id=key, version=version, check=True)
            self.assertFalse(runtime.instances())
