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

    def test_define_without_case_and_diagnose_one_way_branch(self):
        data = json.loads(json.dumps(SAMPLE))
        states = data["flow"]["states"]
        states["核对"]["actions"]["退回"] = {"to": "修改"}
        states["修改"] = {"actions": {"重改": {"to": "修改"}}}
        args = {"name": NAME, "definition": data}
        quoted = dict(args, definition=dict(data, basis=["用户委托"]))
        rejected = call_tool("actrell_define", quoted, project=self.root)
        self.assertEqual(rejected["code"], "definition.basis")
        self.assertIn("删除 basis", rejected["hint"])
        states["修改"]["actions"]["重改"]["purpose"] = "返工"
        rejected = call_tool("actrell_define", args, project=self.root)
        self.assertIn("intelligence", rejected["hint"])
        del states["修改"]["actions"]["重改"]["purpose"]
        preview = call_tool("actrell_define", dict(args, check=True), project=self.root)
        issue, = preview["diagnostics"]
        self.assertEqual(issue["states"], ["修改"])
        self.assertEqual(issue["entries"], [{"from": "核对", "action": "退回", "to": "修改"}])
        self.assertFalse(self.root.exists())
        method = self.runtime.define(**args)
        self.assertEqual(method["inputs"], {"订单": "string"})
        self.assertEqual(self.runtime.instances(), [])
        self.assertEqual(method["diagnostics"], self.runtime.architectures(NAME)["diagnostics"])
        start = self.runtime.start("采样", {"订单": "1"}, version=method["version"])
        self.assertEqual(start["diagnostics"], [issue])
        with self.assertRaises(InvalidRequest):
            self.runtime.define(NAME, SAMPLE)
        fixed = self.runtime.define(NAME, SAMPLE, version=method["version"])
        self.assertNotIn("diagnostics", fixed)
        self.runtime.start("project/其他", {}, definition={"goal": "test"})
        self.assertEqual([row["instance_id"] for row in self.runtime.read(name="采样")["instances"]],
                         [start["instance_id"]])

    def test_delivery_uses_committed_sources_across_steps_and_revisions(self):
        data = json.loads(json.dumps(SAMPLE))
        data["finish"] = {"编号": {"from": {"input": "订单"}},
                          "结果": {"from": {"action": "取样", "field": "读数"}}}
        states = data["flow"]["states"]
        states["采集"]["actions"]["跳过"] = {"to": "核对"}
        states["核对"]["actions"]["寄送"] = {"to": "核对"}
        for backend in ("file", "sqlite"):
            r = Runtime(self.root / backend, config={"storage": {"backend": backend}})
            first = r.start(NAME, {"订单": "A"}, definition=data)
            key = first["instance_id"]
            self.assertEqual(r.instances()[0]["contract_version"], "9.2")
            skipped = r.act(key, "跳过")
            self.assertIn("取样", skipped["gaps"][0])
            with self.assertRaises(InvalidRequest):
                r.act(key, "finish", {}, view_id=skipped["view_id"])
            for number in (7, 0):
                r.act(key, "重采")
                r.act(key, "取样", {"读数": 42}, check=True)
                last = r.act(key, "取样", {"读数": number})
            view = r.act(key, "寄送", view_id=last["view_id"])
            finish = view["actions"]["finish"]
            self.assertEqual(finish["fields"], {})
            self.assertEqual(finish["sources"]["结果"], {"revision": last["revision"], "value": 0})
            with self.assertRaises(InvalidRequest):
                r.act(key, "finish", {"结果": 1}, view_id=view["view_id"])
            done = r.act(key, "finish", {}, view_id=view["view_id"])
            self.assertEqual(done["delivery"], {"结果": 0, "编号": "A"})
            self.assertEqual(r.read(key)["delivery"], done["delivery"])
        for bad in ({"input": "missing"}, {"action": "重采", "field": "读数"}, {"input": []}):
            with self.assertRaises(InvalidRequest):
                self.runtime.define(NAME, dict(data, finish={"bad": {"from": bad}}))
        states["核对"]["actions"]["取样"] = {"to": "核对", "fields": {"读数": {"type": "string"}}}
        with self.assertRaises(InvalidRequest):
            self.runtime.define(NAME, data)

    def test_phase_delta_requires_complete_baseline(self):
        r = self.runtime
        start = r.start(NAME, {"订单": "跨阶段"}, definition=SAMPLE)
        key = start["instance_id"]
        changed = r.act(key, "取样", {"读数": 2}, view_id=start["view_id"])
        self.assertEqual(changed["mode"], "delta")
        self.assertEqual(changed["actions"], r.read(key)["actions"])
        self.assertNotIn("inputs", changed)
        self.assertNotIn("goal", changed)
        partial = r.read(key, "action/重采")
        full = r.act(key, "重采", view_id=partial["view_id"])
        self.assertEqual(full["inputs"], start["inputs"])
        self.assertNotIn("mode", full)
        self.assertEqual(r.act(key, "取样", {"读数": 5})["goal"], start["goal"])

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

    def test_named_architecture_is_independent_of_a_specific_case(self):
        first = self.runtime.start(NAME, {"订单": "A"}, definition=SAMPLE)
        runtime = Runtime(self.root, config={"architecture": "builtin/blackboard"})
        guide = runtime.start("采样")
        self.assertEqual(guide["name"], NAME)
        self.assertEqual(guide["inputs"], {"订单": "string"})
        self.assertEqual(runtime.architectures("采样")["qualified_name"], NAME)
        self.assertEqual(len(runtime.instances()), 1)
        second = call_tool("actrell_start", {"name": "采样", "inputs": {"订单": "B"}}, project=self.root)
        self.assertNotEqual(second["instance_id"], first["instance_id"])
        self.assertEqual(second["definition_id"], first["definition_id"])
        self.assertEqual(runtime.read(first["instance_id"])["inputs"], {"订单": "A"})
        other = self.library / "采样"
        other.mkdir(parents=True)
        (other / "ARCHITECTURE.md").write_text("同名方法")
        for query in (runtime.start, runtime.architectures):
            with self.assertRaises(InvalidRequest) as error:
                query("采样")
            self.assertEqual(error.exception.code, "architecture.ambiguous")
            self.assertCountEqual(error.exception.violation["parameters"]["choices"], [NAME, "user/采样"])
        self.assertEqual(runtime.start(NAME)["version"], first["version"])
        self.assertEqual(runtime.start("user/采样")["original"], "同名方法")
        self.assertEqual(len(runtime.instances()), 2)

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
