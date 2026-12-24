"""Exercise the public kernel without loading the application or its catalog."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[2]), *sys.path]):
    from trellis.kernel import (
        Access, ActionSpec, Actor, Capability, ConcurrentChange, Decision, Driver, Field, Location,
        InvalidState, Operation, OperationSpec, PermissionDenied, Registry, Request, RequestConflict, RevisionConflict,
        Store, create, execute,
    )


class Counter(Driver):
    def decide(self, view, request):
        if request.action == "count":
            return Decision(view.state.get("total", 0))
        if request.action == "inspect":
            values = view.ext("numbers")["values"]
            if not isinstance(values, tuple) or values != view.query("numbers", "values"):
                raise AssertionError("mutable or inconsistent projection")
            return Decision(values)
        if request.action == "adjust":
            return Decision(operations=(Operation("numbers", "add", request.params),))
        return Decision()

    def observe(self, view, changes):
        total = view.state.get("total", 0)
        events = list(view.state.get("events", ()))
        for change in changes:
            events.append(change.event)
            if change.event == "action":
                total += change.details["params"]["amount"]
        return {"total": total, "events": events}


class Model:
    version = "1"
    uses = ()
    driver = Counter
    actions = {
        "increment": {"mode": "write", "params": {"amount": {"type": "int", "required": True}}},
        "count": {"mode": "read"},
        "inspect": {"mode": "read"},
    }
    permissions = {"owner": ["increment", "count", "transition", "adjust", "add", "inspect"]}

    def __init__(self, name, *, settings=None):
        self.name = name
        self.settings = settings or {}


class KernelTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.location = Location(Path(root), "example", root, None)
        self.actor = Actor("a", "owner", primary=True)

    def test_empty_kernel(self):
        store = Store(self.location, Model, self.actor)
        created = create(store, Model("initial"))
        self.assertEqual(created["revision"], 1)
        self.assertEqual(store.read()["extensions"], {})
        stale = store.load()
        increment = Request("increment", {"amount": 3})
        self.assertEqual(execute(store, increment, request_id="once")["revision"], 2)
        before = store.path.read_bytes()
        self.assertTrue(execute(store, increment, request_id="once")["reused"])
        with self.assertRaises(RequestConflict):
            execute(store, Request("increment", {"amount": 5}), request_id="once")
        self.assertEqual(execute(store, Request("count"))["result"], 3)
        self.assertEqual(store.load().states["s1"]["events"], ["activated", "action"])
        stale.changed("obsolete")
        with self.assertRaises(ConcurrentChange):
            store.commit(stale)
        with self.assertRaises(RevisionConflict):
            execute(Store(self.location, Model, self.actor, revision=1), increment)
        self.assertEqual(store.path.read_bytes(), before)

        move = Request("transition", {"model": "next"})
        pinned = Store(self.location, Model, self.actor, revision=2)
        self.assertEqual(execute(pinned, move, request_id="switch")["current_stage"], "s2")
        self.assertTrue(execute(pinned, move, request_id="switch")["reused"])
        self.assertEqual(execute(store, Request("count"))["result"], 0)
        self.assertEqual(execute(store, Request("count"), stage="s1")["result"], 3)
        self.assertEqual(store.read()["stages"]["s1"]["status"], "sealed")

    def test_invalid_snapshot_references_are_rejected_before_evaluation(self):
        store = Store(self.location, Model, self.actor)
        create(store, Model("initial"))
        data = store.read()
        for name in ("../../work.json", "r2.json", "", 1):
            with self.subTest(snapshot=name):
                data["stages"]["s1"]["snapshot"] = name
                before = json.dumps(data)
                store.path.write_text(before)
                with self.assertRaisesRegex(InvalidState, "invalid snapshot reference"):
                    execute(store, Request("increment", {"amount": 1}))
                self.assertEqual(store.path.read_text(), before)

    def test_registered_action_and_operation_share_one_commit(self):
        def add(work, payload, action):
            work.ext("numbers")["values"].append(payload["amount"])
            work.changed("trace", observe=False)
            work.changed("added")

        def adjust(work, call):
            return work.response(total=sum(work.ext("numbers")["values"]))

        plugin = Capability(
            "numbers", initial=lambda context: {"values": []},
            actions={"adjust": ActionSpec("write", adjust, {"amount": Field("int", required=True)}, operations_first=True)},
            operations={"add": OperationSpec(add, Access(feature="arithmetic"))},
            queries={"values": lambda work: work.ext("numbers")["values"]},
        )
        registry = Registry(plugin)
        denied = Store(self.location, Model, self.actor, registry=registry)
        create(denied, Model("initial"))
        request = Request("adjust", {"amount": 7})
        with self.assertRaises(PermissionDenied):
            execute(denied, request)
        actor = Actor("a", "owner", primary=True, features=frozenset({"arithmetic"}))
        store = Store(self.location, Model, actor, registry=registry)
        self.assertEqual(execute(store, request, check=True)["total"], 7)
        self.assertEqual(store.read()["revision"], 1)
        self.assertEqual(execute(store, request)["total"], 7)
        self.assertEqual(store.load().states["s1"]["events"], ["activated", "added"])
        self.assertEqual(execute(store, Request("inspect"))["result"], [7])
        self.assertEqual(store.read()["revision"], 2)
