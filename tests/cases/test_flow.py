"""Declared transitions and architecture code share one request boundary."""

import json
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

    def test_same_name_in_next_phase_needs_its_own_view(self):
        definition = deepcopy(DEFINITION)
        definition["flow"]["states"]["approved"]["actions"]["approve"] = {"to": "paid"}
        for runtime, _ in self.runtimes():
            path = runtime.catalog.project.path("project/审核")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(definition))
            first = runtime.start("审核", {})
            other = runtime.read(first["instance_id"])
            runtime.act(first["view_id"], "approve")
            with self.assertRaises(InvalidRequest) as rejected:
                runtime.act(other["view_id"], "approve")
            latest = rejected.exception.violation["parameters"]["latest"]
            self.assertEqual(runtime.act(latest["view_id"], "approve")["phase"], "paid")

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
                    runtime.act(start["view_id"], action, {})
            again = runtime.act(start["view_id"], "return")
            view = runtime.act(again["view_id"], "approve")
            self.assertEqual(view["phase"], "approved")
            self.assertIn("amount", view["actions"]["pay"]["fields"])
            with self.assertRaises(InvalidRequest):
                runtime.act(view["view_id"], "pay", {"amount": "42"})
            payment = {"amount": 42}
            preview = runtime.act(view["view_id"], "pay", payment, check=True)
            self.assertEqual(preview["would_phase"], "paid")
            self.assertEqual(runtime.read(instance)["revision"], 3)
            receipt = runtime.act(view["view_id"], "pay", payment)
            self.assertEqual(set(receipt["actions"]), {"finish"})
            runtime = Runtime(runtime.root)
            history = runtime.read(instance, "events", since=3)["detail"]["items"]
            self.assertEqual(history["4"]["values"], {"amount": 42, "currency": "CNY"})
            self.assertEqual(history["4"]["from"], "approved")
            self.assertEqual(history["4"]["to"], "paid")
            self.assertTrue(runtime.act(view["view_id"], "pay", payment)["reused"])
            self.assertTrue(runtime.act(runtime.read(instance)["view_id"], "finish", {"result": "ok"})["completed"])

    def test_mixed_flow_rollback_and_finish(self):
        for runtime, version in self.runtimes(PROGRAM):
            key = review_fixture(runtime, "bill", DEFINITION, {"lines": [13, 29]})
            start = runtime.start("bill", {"lines": [13, 29]}, definition_id=key, version=version)
            instance = start["instance_id"]
            self.assertEqual(set(start["actions"]), {"approve"})
            with self.assertRaises(InvalidRequest):
                runtime.act(start["view_id"], "return")
            runtime.act(start["view_id"], "approve")
            before = runtime.read(instance)
            self.assertEqual(before["observation"]["previous"], "review")
            with self.assertRaises(InvalidRequest) as failure:
                runtime.act(before["view_id"], "pay", {"amount": 41})
            self.assertIn("amount", failure.exception.violation["parameters"]["need"])
            self.assertEqual(runtime.read(instance)["revision"], before["revision"])
            paid = runtime.act(before["view_id"], "pay", {"amount": 42})
            self.assertEqual(paid["result"]["accepted_phase"], "approved")
            self.assertEqual(paid["phase"], "paid")
            with self.assertRaises(InvalidRequest):
                runtime.act(runtime.read(instance)["view_id"], "finish", {"result": 41})
            self.assertTrue(runtime.act(runtime.read(instance)["view_id"], "finish", {"result": 42})["completed"])

    def test_long_running_recovery_and_concurrency(self):
        definition = deepcopy(DEFINITION)
        definition["flow"]["states"]["paid"]["actions"] = {"next": {"to": "review"}}
        for runtime, version in self.runtimes(PROGRAM):
            key = review_fixture(runtime, "bill", definition, {"lines": [30, 12]})
            instance = runtime.start("bill", {"lines": [30, 12]}, definition_id=key, version=version)["instance_id"]
            approved = runtime.act(runtime.read(instance)["view_id"], "approve")
            backend = runtime.configuration()["storage"]["backend"]
            transaction = {"file": "actrell.storage.file.FileTransaction",
                           "sqlite": "actrell.storage.sqlite.SQLiteTransaction"}[backend]
            with patch(transaction + ".commit", side_effect=OSError("interrupt")), self.assertRaises(OSError):
                runtime.act(approved["view_id"], "pay", {"amount": 42})
            resumed = Runtime(runtime.root)
            self.assertEqual(resumed.read(instance)["interrupted"], "pay")
            first = resumed.act(resumed.read(instance)["view_id"], "retry")
            self.assertEqual((first["phase"], first["revision"]), ("paid", 3))
            self.assertEqual(set(first["actions"]), {"next", "finish"})
            review = resumed.act(first["view_id"], "next")
            payment = resumed.act(review["view_id"], "approve")
            with ThreadPoolExecutor(3) as writers:
                payments = [writers.submit(resumed.act, payment["view_id"], "pay", {"amount": 42})
                            for _ in range(3)]
                self.assertEqual(sum(job.result().get("reused", False) for job in payments), 2)
            before = resumed.read(instance)
            self.assertTrue(resumed.act(resumed.read(instance)["view_id"], "finish", {"result": 42})["completed"])
            events = resumed.read(instance, "events")["detail"]["items"]
            self.assertEqual([rev for rev, row in events.items() if row["action"] == "pay"], ["3", "6"])
            self.assertEqual(events["3"]["result"], first["result"])
            with self.assertRaises(InvalidState):
                resumed.act(before["view_id"], "next")

    def test_observer_cannot_expand_flow_or_enable_finish(self):
        for runtime, version in self.runtimes('def observe(ctx): return {"actions": {"pay": {}}}'):
            key = runtime.compile("bill", definition=DEFINITION, version=version)["definition_id"]
            with self.assertRaises(DeclarationError):
                runtime.start("bill", {}, definition_id=key, version=version, check=True)
            self.assertFalse(runtime.instances())
