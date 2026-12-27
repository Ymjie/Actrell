"""The host can author and reuse a declaration from an empty business project."""

import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from actrell import InvalidRequest, Runtime
from actrell.tools import call_tool

from . import IsolatedHome

NAME = "project/采样"
SAMPLE = {
    "goal": "核对样本", "records": False,
    "inputs": {"订单": {"type": "string"}},
    "flow": {"initial": "采集", "states": {
        "采集": {"actions": {"取样": {"to": "核对", "fields": {"读数": {"type": "integer"}}}}},
        "核对": {"can_finish": True, "actions": {"重采": {"to": "采集"}}},
    }},
}


class ProjectTests(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.root = self.home / "project"
        self.runtime = Runtime(self.root)
        self.path = self.root / ".actrell/v9/architectures/采样.json"

    def test_preview_and_rejection_leave_no_files(self):
        inputs = {"订单": "012"}
        for broken in (dict(SAMPLE, flow={}), dict(SAMPLE, execute="script"),
                       dict(SAMPLE, intelligence={"missing": {"purpose": "验证"}})):
            with self.assertRaises(InvalidRequest):
                self.runtime.start(NAME, inputs, definition=broken)
        for name in ("project/", "project/..", "project/a/b", "project/../outside"):
            with self.assertRaises(InvalidRequest):
                self.runtime.start(name, inputs, definition=SAMPLE)
        with self.assertRaises(InvalidRequest):
            self.runtime.start(NAME, {"订单": 12}, definition=SAMPLE)
        preview = self.runtime.start(NAME, inputs, definition=SAMPLE, check=True)
        self.assertTrue(preview["check"])
        self.assertFalse(self.root.exists())
        self.assertFalse((self.home / "definitions").exists())

    def test_snapshots_discovery_and_reuse_without_packages(self):
        with patch("actrell.catalog.libraries.BUILTIN", self.home / "empty"):
            for backend in ("file", "sqlite"):
                root = self.root / backend
                runtime = Runtime(root, config={"storage": {"backend": backend}})
                start = runtime.start(NAME, {"订单": "private"}, definition=SAMPLE)
                key = start["instance_id"]
                info = runtime.architectures(NAME)
                self.assertEqual(info["version"], start["version"])
                self.assertEqual(runtime.architectures()["architectures"][0]["goal"], SAMPLE["goal"])
                self.assertNotIn("private", json.dumps(info["definition"]))
                self.assertEqual(runtime.start()["project"][0]["name"], NAME)
                bound = Runtime(root, config={"architecture": NAME})
                self.assertEqual(bound.start()["inputs"], {"订单": "string"})
                self.assertEqual(bound.start(inputs={"订单": "new"})["definition_id"], start["definition_id"])
                self.assertEqual(runtime.start(NAME, {"订单": "3"}, definition=info["definition"])["version"], start["version"])
                changed = dict(SAMPLE, goal="仅核对新样本")
                for version in (None, "stale"):
                    with self.assertRaises(InvalidRequest) as caught:
                        runtime.start(NAME, {"订单": "4"}, definition=changed, version=version)
                    self.assertEqual(caught.exception.code, "project.conflict")
                self.assertEqual(len(runtime.instances()), 3)
                updated = runtime.start(NAME, {"订单": "4"}, definition=changed, version=start["version"])
                self.assertNotEqual(updated["version"], start["version"])
                with self.assertRaises(InvalidRequest):
                    runtime.start(NAME, {"订单": "5"}, version=start["version"])
                old = Runtime(root).read(key)
                self.assertEqual(old["goal"], SAMPLE["goal"])
                view = runtime.act(key, "取样", {"读数": 0}, view_id=old["view_id"])
                self.assertIn("finish", view["actions"])
                self.assertTrue(runtime.act(key, "finish", {"result": 0}, view_id=view["view_id"])["completed"])
        self.assertEqual(self.runtime.start()["project"], [])

    def test_relay_and_conflict_recovery_without_an_extra_read(self):
        for backend in ("file", "sqlite"):
            root = self.root / backend
            runtime = Runtime(root, config={"storage": {"backend": backend}})
            initial = runtime.start(NAME, {}, definition={"goal": "计量"})
            key = initial["instance_id"]
            view = initial
            for i in range(5):
                view = runtime.act(key, "record", {"name": str(i), "value": "长" * 800}, view_id=view["view_id"])
                self.assertEqual(view["mode"], "delta")
                self.assertEqual(view["actions"], initial["actions"])
            request = {"instance_id": key, "action": "finish", "values": {"result": 5}, "view_id": initial["view_id"]}
            for extra in ({}, {"expected_revision": 0}):
                denied = call_tool("actrell_act", {**request, **extra}, project=root)
                self.assertFalse(denied["accepted"])
                self.assertEqual(denied["changes"]["total"], 5)
                self.assertEqual(list(denied["changes"]["recent"]), ["4", "5", "6"])
                self.assertEqual(denied["changes"]["recent"]["6"]["ref"], "record/4")
                self.assertEqual(denied["latest"]["view_id"], view["view_id"])
                self.assertLess(len(json.dumps(denied, ensure_ascii=False)), 1500)
            request["view_id"] = denied["latest"]["view_id"]
            self.assertTrue(call_tool("actrell_act", request, project=root)["completed"])

    def test_competing_create_and_replace(self):
        def create(i, version=None):
            return call_tool("actrell_start", {"name": NAME, "definition": {"goal": str(i)},
                                              "inputs": {}, **({"version": version} if version else {})}, project=self.root)

        version = None
        for offset in (0, 4):
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(lambda i: create(i, version), range(offset, offset + 4)))
            winner, = [r for r in results if r["accepted"]]
            self.assertEqual([r["code"] for r in results if not r["accepted"]], ["project.conflict"] * 3)
            self.assertEqual(json.loads(self.path.read_text())["goal"], winner["goal"])
            version = winner["version"]
        self.assertEqual(len(self.runtime.instances()), 2)
        self.path.write_text("broken")
        self.assertTrue(self.runtime.start()["diagnostics"])
        self.assertFalse(create(8)["accepted"])
        self.assertEqual(self.path.read_text(), "broken")
