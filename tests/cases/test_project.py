"""The host can author and reuse a declaration from an empty business project."""

import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from actrell import InvalidRequest, Runtime
from actrell.tools import call_tool

from . import IsolatedHome, write_method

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
        self.path = self.root / ".actrell/v9.4/architectures/采样.json"

    def test_file_without_case_and_diagnose_one_way_branch(self):
        data = json.loads(json.dumps(SAMPLE))
        states = data["flow"]["states"]
        states["核对"]["actions"]["退回"] = {"to": "修改"}
        states["修改"] = {"actions": {"重改": {"to": "修改"}}}
        def inspect(method):
            write_method(self.root, NAME, method)
            return call_tool("actrell_read", {"name": NAME, "ref": "architecture"}, project=self.root)

        missing = inspect({})
        self.assertIn("ref=architecture", missing["hint"])
        self.assertEqual(inspect(dict(data, basis=["用户委托"]))["code"], "definition.basis")
        states["修改"]["actions"]["重改"]["purpose"] = "返工"
        self.assertIn("intelligence", inspect(data)["hint"])
        del states["修改"]["actions"]["重改"]["purpose"]
        method = inspect(data)
        issue, = method["diagnostics"]
        self.assertEqual(issue["states"], ["修改"])
        self.assertEqual(issue["entries"], [{"from": "核对", "action": "退回", "to": "修改"}])
        self.assertEqual(method["inputs"], {"订单": "string"})
        self.assertEqual(self.runtime.instances(), [])
        self.assertEqual(method["diagnostics"], self.runtime.architectures(NAME)["diagnostics"])
        start = self.runtime.start("采样", {"订单": "1"}, version=method["version"])
        self.assertEqual(start["diagnostics"], [issue])
        fixed = inspect(SAMPLE)
        self.assertNotIn("diagnostics", fixed)
        write_method(self.root, "其他", {"goal": "test"})
        self.runtime.start("其他", {})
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
            write_method(r.root, NAME, data)
            first = r.start(NAME, {"订单": "A"})
            key = first["instance_id"]
            self.assertEqual(r.instances()[0]["contract_version"], "9.4")
            skipped = r.act(r.read(key)["view_id"], "跳过")
            self.assertIn("取样", skipped["gaps"][0])
            with self.assertRaises(InvalidRequest):
                r.act(skipped["view_id"], "finish", {})
            for number in (7, 0):
                r.act(r.read(key)["view_id"], "重采")
                r.act(r.read(key)["view_id"], "取样", {"读数": 42}, check=True)
                last = r.act(r.read(key)["view_id"], "取样", {"读数": number})
            view = r.act(last["view_id"], "寄送")
            finish = view["actions"]["finish"]
            self.assertEqual(finish["fields"], {})
            self.assertEqual(finish["sources"]["结果"], {"revision": last["revision"], "value": 0})
            with self.assertRaises(InvalidRequest):
                r.act(view["view_id"], "finish", {"结果": 1})
            done = r.act(view["view_id"], "finish", {})
            self.assertEqual(done["delivery"], {"结果": 0, "编号": "A"})
            self.assertEqual(r.read(key)["delivery"], done["delivery"])
        for bad in ({"input": "missing"}, {"action": "重采", "field": "读数"}, {"input": []}):
            with self.assertRaises(InvalidRequest):
                write_method(self.root, NAME, dict(data, finish={"bad": {"from": bad}}))
                self.runtime.start(NAME)
        states["核对"]["actions"]["取样"] = {"to": "核对", "fields": {"读数": {"type": "string"}}}
        for spec, difference in (({"type": "string"}, "type"),
                                 ({"type": "integer", "description": "第二次"}, "description")):
            states["核对"]["actions"]["取样"]["fields"]["读数"] = spec
            write_method(self.root, NAME, data)
            issue = call_tool("actrell_read", {"name": NAME, "ref": "architecture"}, project=self.root)
            self.assertEqual(issue["field"], "finish.结果.from")
            self.assertEqual(set(issue["states"]), {"采集", "核对"})
            self.assertEqual(issue["differences"], [difference])

    def test_first_counterexample_for_sources_and_signature_cycles(self):
        data = json.loads(json.dumps(SAMPLE))
        data["inputs"]["批号"] = {"required": False}
        data["inputs"]["地区"] = {"default": "北"}
        data["finish"] = {"结果": {"from": {"action": "取样", "field": "读数"}},
                          "批号": {"from": {"input": "批号"}}, "归属": {"from": {"input": "地区"}}}
        states = data["flow"]["states"]
        states["采集"]["actions"]["略过"] = {"to": "核对"}
        write_method(self.root, NAME, data)
        issues = self.runtime.start(NAME)["diagnostics"]
        self.assertEqual([item["field"] for item in issues], ["finish.结果.from", "finish.批号.from"])
        self.assertEqual(issues[0]["path"], ["略过", "finish"])
        del states["采集"]["actions"]["略过"]
        write_method(self.root, NAME, data)
        self.assertEqual(len(self.runtime.start(NAME)["diagnostics"]), 1)
        states["采集"]["actions"]["取样"]["fields"]["读数"]["required"] = False
        data["participation"] = [{"level": "verified", "actions": ["取样"], "different_from": "重采"},
                                 {"level": "verified", "actions": ["重采"], "different_from": "取样"}]
        write_method(self.root, NAME, data)
        issues = self.runtime.start(NAME)["diagnostics"]
        self.assertEqual(issues[0]["path"], ["取样", "finish"])
        self.assertEqual(issues[-2]["code"], "participation.source_gap")
        self.assertEqual(issues[-1]["code"], "participation.cycle")
        self.assertEqual(issues[-1]["path"], ["取样", "重采", "取样"])

    def test_phase_delta_requires_complete_baseline(self):
        r = self.runtime
        write_method(r.root, NAME, SAMPLE)
        start = r.start(NAME, {"订单": "跨阶段"})
        key = start["instance_id"]
        changed = r.act(start["view_id"], "取样", {"读数": 2})
        self.assertEqual(changed["mode"], "delta")
        self.assertEqual(changed["actions"], r.read(key)["actions"])
        self.assertNotIn("inputs", changed)
        self.assertNotIn("goal", changed)
        partial = r.read(key, "action/重采")
        full = r.act(partial["view_id"], "重采")
        self.assertEqual(full["inputs"], start["inputs"])
        self.assertNotIn("mode", full)
        self.assertEqual(r.act(full["view_id"], "取样", {"读数": 5}, full=True)["goal"], start["goal"])

    def test_preview_and_rejection_leave_only_source(self):
        inputs = {"订单": "012"}
        for broken in (dict(SAMPLE, flow={}), dict(SAMPLE, execute="script"),
                       dict(SAMPLE, intelligence={"missing": {"purpose": "验证"}})):
            with self.assertRaises(InvalidRequest):
                write_method(self.root, NAME, broken)
                self.runtime.start(NAME, inputs)
        for name in ("project/", "project/..", "project/a/b", "project/../outside"):
            with self.assertRaises(InvalidRequest):
                self.runtime.start(name, inputs)
        write_method(self.root, NAME, SAMPLE)
        with self.assertRaises(InvalidRequest):
            self.runtime.start(NAME, {"订单": 12})
        preview = self.runtime.start(NAME, inputs, check=True)
        self.assertTrue(preview["check"])
        self.assertEqual([p for p in self.root.rglob("*") if p.is_file()], [self.path])
        self.assertFalse((self.home / "definitions").exists())

    def test_snapshots_discovery_and_reuse_without_packages(self):
        with patch("actrell.catalog.libraries.BUILTIN", self.home / "empty"):
            for backend in ("file", "sqlite"):
                root = self.root / backend
                runtime = Runtime(root, config={"storage": {"backend": backend}})
                write_method(root, NAME, SAMPLE)
                start = runtime.start(NAME, {"订单": "private"})
                key = start["instance_id"]
                info = runtime.architectures(NAME)
                self.assertEqual(info["version"], start["version"])
                self.assertEqual(runtime.architectures()["architectures"][0]["goal"], SAMPLE["goal"])
                self.assertNotIn("private", json.dumps(info["definition"]))
                self.assertEqual(runtime.start()["project"][0]["name"], NAME)
                bound = Runtime(root, config={"architecture": NAME})
                self.assertEqual(bound.start()["inputs"], {"订单": "string"})
                self.assertEqual(bound.start(inputs={"订单": "new"})["definition_id"], start["definition_id"])
                self.assertEqual(runtime.start(NAME, {"订单": "3"})["version"], start["version"])
                changed = dict(SAMPLE, goal="仅核对新样本")
                write_method(root, NAME, changed)
                updated = runtime.start(NAME, {"订单": "4"})
                self.assertNotEqual(updated["version"], start["version"])
                with self.assertRaises(InvalidRequest):
                    runtime.start(NAME, {"订单": "5"}, version=start["version"])
                old = Runtime(root).read(key)
                self.assertEqual(old["goal"], SAMPLE["goal"])
                view = runtime.act(old["view_id"], "取样", {"读数": 0})
                self.assertIn("finish", view["actions"])
                self.assertTrue(runtime.act(view["view_id"], "finish", {"result": 0})["completed"])
        self.assertEqual(self.runtime.start()["project"], [])

    def test_named_architecture_is_independent_of_a_specific_case(self):
        write_method(self.root, NAME, SAMPLE)
        first = self.runtime.start(NAME, {"订单": "A"})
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
            write_method(root, NAME, {"goal": "计量"})
            initial = runtime.start(NAME, {})
            key = initial["instance_id"]
            view = runtime.read(key)
            for i in range(5):
                view = runtime.act(view["view_id"], "record", {"name": str(i), "value": "长" * 800})
                self.assertEqual(view["mode"], "delta")
                self.assertEqual(view["actions"], initial["actions"])
            request = {"action": "finish", "values": {"result": 5}, "view_id": initial["view_id"]}
            for extra in ({}, {"expected_revision": 0}):
                denied = call_tool("actrell_act", {**request, **extra}, project=root)
                self.assertFalse(denied["accepted"])
                self.assertEqual(denied["changes"]["total"], 5)
                self.assertEqual(list(denied["changes"]["recent"]), ["4", "5", "6"])
                self.assertEqual(denied["changes"]["recent"]["6"]["ref"], "record/4")
                self.assertEqual(denied["latest"]["actions"], view["actions"])
                self.assertLess(len(json.dumps(denied, ensure_ascii=False)), 1500)
            request["view_id"] = denied["latest"]["view_id"]
            self.assertTrue(call_tool("actrell_act", request, project=root)["completed"])

    def test_search_versions_and_structural_diff(self):
        run = self.runtime
        write_method(self.root, NAME, SAMPLE)
        write_method(self.root, "备用", {"goal": "核对标签"})
        self.assertEqual(run.read(ref="architectures", query="读数")["total"], 1)
        page = run.read(ref="architectures", query="核对", limit=1)
        self.assertEqual(page["total"], 2)
        other = run.read(ref="architectures", query="核对", offset=page["next_offset"])
        self.assertNotEqual(other["architectures"], page["architectures"])
        self.assertFalse(run.read(ref="versions", name=NAME)["versions"])
        run.architectures(NAME)
        self.assertEqual(run.read(name=NAME, ref="versions")["total"], 1)
        with self.assertRaises(InvalidRequest):
            run.read(name=NAME, ref="diff", against={"name": NAME, "version": ""})
        first = run.read(name="采样", ref="architecture")
        run.read(name=NAME, ref="architecture")
        self.assertEqual(run.read(name=NAME, ref="versions")["total"], 1)
        changed = json.loads(json.dumps(SAMPLE))
        changed["inputs"]["货号"] = {"type": "integer"}
        changed["flow"]["states"]["采集"]["actions"]["取样"]["to"] = "采集"
        changed["flow"]["states"]["采集"]["actions"]["完工"] = {"to": "核对"}
        write_method(self.root, NAME, changed)
        before = {"name": NAME, "version": first["version"]}
        diff = call_tool("actrell_read", {**before, "ref": "diff", "against": {"name": "采样"}}, project=self.root)
        self.assertEqual(diff["new_required_inputs"], ["货号"])
        steps = diff["differences"]["flow"]["states"]["采集"]["actions"]
        self.assertEqual(steps["取样"]["to"], {"before": "核对", "after": "采集"})
        self.assertIn("after", steps["完工"])
        self.assertEqual(run.read(name=NAME, ref="versions")["total"], 1)
        self.assertEqual(run.read(name=NAME, ref="architecture")["version"], diff["right"]["version"])
        self.path.write_text("broken")
        self.assertEqual(run.read(name=NAME, ref="versions")["total"], 2)
        self.assertNotIn("货号", run.read(**before, ref="definition")["definition"]["inputs"])
        self.assertFalse(run.instances())

    def test_history_checks_a_copy_without_publishing_or_borrowing_identity(self):
        data = dict(SAMPLE, finish={"结果": {"from": {"action": "取样", "field": "读数"}}})
        for backend in ("file", "sqlite"):
            r = Runtime(self.root / backend, config={"storage": {"backend": backend}})
            write_method(r.root, NAME, data)
            start = r.start(NAME, {"订单": "A"})
            key = start["instance_id"]
            r.act(r.read(key)["view_id"], "取样", {"读数": 0})
            r.act(r.read(key)["view_id"], "重采")
            last = r.act(r.read(key)["view_id"], "取样", {"读数": 7})
            r.act(last["view_id"], "finish", {})
            before = r.read(key, "events")
            self.assertEqual(r.read(key, "replay", against={"name": NAME})["status"], "compatible")
            row, = r.read(name=NAME, ref="usage")["versions"]
            self.assertEqual((row["steps"], row["revisits"]), ({"4": 1}, {"采集": 1, "核对": 1}))
            self.assertEqual(row["sources"]["结果"]["count"], 1)
            for changed, revision in ((dict(data, inputs={"批号": {}}), 1),
                                      (dict(data, participation=[{"actions": ["取样"], "level": "local"}]), 2),
                                      (dict(data, finish={"结果": {"from": {"input": "订单"}}}), 5)):
                write_method(r.root, NAME, changed)
                replay = r.read(key, "replay", against={"name": NAME})
                self.assertEqual((replay["status"], replay["at"]), ("incompatible", revision))
            self.assertEqual(before, r.read(key, "events"))
            self.assertEqual(r.read(name=NAME, ref="versions")["total"], 1)
            self.assertEqual(len(r.instances()), 1)
            self.assertEqual(r.trials(), [])
            self.assertEqual(r.read(key, "replay", against={"name": "builtin/blackboard"})["status"], "insufficient")

    def test_competing_replacements(self):
        write_method(self.root, NAME, SAMPLE)
        version = self.runtime.start(NAME)["version"]

        def replace(i):
            name = f"project/候选{i}"
            write_method(self.root, name, {"goal": str(i)})
            try:
                return self.runtime.architectures(NAME, replace=name, version=version)
            except InvalidRequest as error:
                self.assertEqual(error.code, "project.conflict")
                return None

        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(replace, range(4)))
        winner, = [r for r in results if r]
        self.assertEqual(self.runtime.start(NAME)["version"], winner["version"])
        self.assertEqual(self.runtime.instances(), [])
        self.path.write_text("broken")
        self.assertTrue(self.runtime.start()["diagnostics"])
