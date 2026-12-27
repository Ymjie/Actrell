"""Public guidance is pinned independently and follows the caller's actual view."""

import json
import subprocess
import sys
from pathlib import Path

from actrell import InvalidRequest, Runtime, failure
from actrell.tools import call_tool, list_tools
from actrell.tools.mcp_server import Connection

from . import IsolatedHome, write_method


class Guidance(IsolatedHome):
    def test_optional_marker_in_declaration_is_diagnosed_before_start(self):
        runtime = Runtime(self.home / "work")
        write_method(runtime.root, "签收", {
            "goal": "签收", "flow": {"initial": "到货", "states": {
                "到货": {"actions": {"登记": {"fields": {"备注?": {"type": "string"}}, "to": "已收"}}},
                "已收": {"can_finish": True}}}})
        warning, = runtime.read(name="签收", ref="architecture")["diagnostics"]
        self.assertEqual(warning["field"], "flow.states.到货.actions.登记.fields.备注?")
        self.assertIn("required", warning["hint"])
        self.assertEqual(runtime.instances(), [])
        view = runtime.start("签收", {})
        self.assertEqual(view["actions"]["登记"]["fields"], {"备注??": "string"})
        self.assertTrue(runtime.act(view["view_id"], "登记", {"备注?": "已收"})["accepted"])

    def project(self, backend="file"):
        root = self.home / backend
        runtime = Runtime(root, config={"storage": {"backend": backend}})
        write_method(root, "核对", {
            "goal": "核对票据", "records": False, "inputs": {"日期": {"type": "string"}},
            "flow": {"initial": "待核", "states": {
                "待核": {"actions": {"确认": {"to": "完成", "fields": {"行": {"type": "array", "items": {
                    "type": "object", "fields": {"金额": {"type": "integer"}}}}}}}},
                "完成": {"can_finish": True}}},
            "intelligence": {"确认": {"purpose": "票据是否一致？", "criteria": ["核对原始票据"],
                                     "context": {"原文": "长" * 950}}}})
        info = runtime.read(name="核对", ref="architecture")
        path = Path(info["guidance_path"])
        path.parent.mkdir(parents=True)
        return runtime, path

    def write(self, path, hint):
        rules = {
            "bill.date": {"when": {"action": "start", "field": "日期"}, "hint": "取开票日"},
            "bill.check": {"when": {"action": "确认", "phase": "待核", "field": "行[].金额"}, "hint": hint},
            "bill.amount": {"when": {"field": "行[].金额", "code": "field.type"},
                            "hint": "按分填写整数", "detail": "一元等于一百分", "example": {"金额": 100}},
        }
        path.write_text(json.dumps({"rules": rules}))

    def test_project_snapshot_owner_and_help(self):
        for backend in ("file", "sqlite"):
            runtime, path = self.project(backend)
            self.write(path, "首次指引")
            self.assertEqual(runtime.start("核对")["hints"][0]["hint"], "取开票日")
            view = runtime.start("核对", {"日期": "今天"})
            card = view["actions"]["确认"]
            self.assertEqual(card["criteria"], ["核对原始票据"])
            self.assertIn("行", card["fields"])
            self.assertEqual(len(card["context"]["原文"]), 950)
            self.assertEqual(card["hints"], [{"hint": "首次指引", "help_ref": "help/bill.check"}])
            self.write(path, "修订指引")
            new = runtime.start("核对", {"日期": "明天"})
            self.assertEqual(view["definition_id"], new["definition_id"])
            self.assertEqual(new["version"], view["version"])
            self.assertNotEqual(new["guidance_version"], view["guidance_version"])
            self.assertEqual(runtime.read(name="核对", ref="help/bill.check")["detail"]["hint"], "修订指引")
            path.unlink()
            old = runtime.read(view_id=view["view_id"], ref="help/bill.check")["detail"]
            self.assertEqual(old["source"], str(path.relative_to(runtime.root)))
            self.assertEqual(old["hint"], "首次指引")
            self.assertEqual(old["guidance_version"], view["guidance_version"])
            missing = runtime.start("核对", {"日期": "后天"})
            with self.assertRaises(InvalidRequest) as caught:
                runtime.act(missing["view_id"], "确认", {})
            issue = failure(caught.exception)
            self.assertEqual(issue["diagnostic"]["code"], "guidance.missing")
            self.assertEqual(issue["owner"], "architecture")
            self.assertIn("need", issue)
            path.write_text("{")
            self.assertEqual(runtime.start("核对")["diagnostics"][0]["code"], "guidance.invalid")

    def test_repair_depth_across_transports_and_independent_views(self):
        runtime, path = self.project()
        self.write(path, "请核对")
        view = runtime.start("核对", {"日期": "今天"})
        other = runtime.read(view["instance_id"])
        args = {"action": "确认", "values": {"行": [{"金额": "1"}]}, "view_id": view["view_id"]}
        tools = list_tools()
        connection = Connection(runtime.root)
        initial = connection.call("actrell_act", args)
        self.assertEqual(initial["rule_id"], "bill.amount")
        self.assertEqual(initial["field"], "行[0].金额")
        self.assertEqual(initial["latest"]["view_id"], args["view_id"])
        self.assertNotIn("example", initial)
        self.assertEqual(runtime.read(view_id=args["view_id"], ref=initial["help_ref"])["detail"]["example"], {"金额": 100})
        cmd = [sys.executable, "-B", "-m", "actrell", "--project", str(runtime.root), "act", "--json", "-"]
        proc = subprocess.run(cmd, input=json.dumps(args), capture_output=True, text=True)
        self.assertEqual(json.loads(proc.stderr), initial)
        args["values"]["行"][0]["金额"] = 1.5
        self.assertNotIn("example", connection.call("actrell_act", dict(args, check=True)))
        self.assertNotIn("example", connection.call("actrell_act", dict(args, view_id=other["view_id"])))
        with self.assertRaises(InvalidRequest) as caught:
            runtime.act(**args)
        self.assertEqual(failure(caught.exception)["example"], {"金额": 100})
        args["values"]["行"][0]["金额"] = 150
        success = connection.call("actrell_act", args)
        self.assertEqual(success["revision"], 2)
        self.assertNotIn("hints", success["actions"]["finish"])
        self.assertTrue(runtime.act(**args)["reused"])
        self.assertEqual(list_tools(), tools)
        self.assertEqual(call_tool("actrell_act", {}, project=runtime.root)["owner"], "core")

    def test_packaged_rules_and_dynamic_signals(self):
        runtime = Runtime(self.home / "work")
        start = runtime.start("builtin/blackboard", {"task": "核对库存"})
        view = runtime.act(start["view_id"], "提交进展", {"后续问题": [{"问题": "欠货", "理由": "影响库存", "必要": True}]})
        self.assertIn("1 项", view["actions"]["提交进展"]["hints"][0]["hint"])
        self.assertNotIn("signals", view["observation"])
        data = {"发现": [{"内容": "10", "来源": "清单"}, {"内容": "2", "来源": "出库"}],
                "判断": {"类型": "直接", "问题": "欠货", "结论": "8", "依据": "10-2"}}
        with self.assertRaises(InvalidRequest) as caught:
            runtime.act(view["view_id"], "提交进展", data)
        error = failure(caught.exception)
        self.assertEqual(error["rule_id"], "board.direct")
        self.assertIn("推导", error["hint"])
        data["判断"]["类型"] = "推导"
        view = runtime.act(view["view_id"], "提交进展", data)
        self.assertNotIn("hints", view["actions"]["提交进展"])

    def test_package_releases_advice_independently(self):
        self.install_fixture("research-brief")
        runtime = Runtime(self.home / "work")
        name = "user/research-brief"
        first = runtime.start(name, {"topic": "馆藏"})
        source = self.library / "research-brief"
        path = source / "guidance" / (first["definition_id"] + ".json")
        path.write_text(json.dumps({"rules": {"brief.finish": {"when": {"action": "finish"}, "hint": "逐条查证"}}}))
        second = runtime.start(name, {"topic": "复查"})
        self.assertEqual(second["definition_id"], first["definition_id"])
        self.assertNotEqual(second["guidance_version"], first["guidance_version"])
        material = runtime.definitions(name, reconstruct=first["definition_id"])
        self.assertNotIn("逐条查证", str(material))
        target = self.home / "export"
        runtime.definitions(name, export=first["definition_id"], output=target)
        self.assertTrue((target / "guidance" / path.name).is_file())
        self.assertTrue((target / "reviews" / path.name).is_file())

    def test_specific_recovery_with_latest(self):
        runtime = Runtime(self.home / "work")
        write_method(runtime.root, "计数", {"goal": "计数", "flow": {"initial": "待核", "states": {
            "待核": {"actions": {"核实": {"fields": {"总数": {"type": "integer"}}, "to": "完成"}}},
            "完成": {"can_finish": True}}}})
        view = runtime.start("计数", {})
        other = runtime.read(view["instance_id"])
        runtime.act(other["view_id"], "record", {"name": "初数", "value": 3})
        with self.assertRaises(InvalidRequest) as caught:
            runtime.act(view["view_id"], "核实", {"总数": "三"})
        issue = failure(caught.exception)
        self.assertEqual(issue["latest"]["revision"], 2)
        self.assertEqual(issue["owner"], "architecture")
        self.assertEqual(issue["field"], "总数")
        self.assertEqual(issue["rule_id"], "field.type")
        self.assertIn("expected", issue["hint"])
        self.assertTrue(runtime.act(issue["latest"]["view_id"], "核实", {"总数": 3})["accepted"])

    def test_identity_recovery_with_latest(self):
        error = InvalidRequest("需要异人", code="identity.same_subject", field="profile", latest={"revision": 4})
        issue = failure(error)
        self.assertIn("不同", issue["hint"])
        self.assertEqual(issue["latest"], {"revision": 4})
        self.assertEqual(Runtime(self.home).read(ref=issue["help_ref"])["detail"]["hint"], issue["hint"])
