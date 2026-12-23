"""Exercise the public CLI in projects with no dependency on the repository's apps."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

if __package__:
    from .fixtures import project, save
else:
    from fixtures import project, save


TRELLIS = Path(__file__).resolve().parents[1]
MERGE = ["invoke", "lists:files:merge", "--operation", "join", "--input", "a=a@1", "--input", "b=b@1",
         "--output", "table=merged.json"]
RENDER = ["invoke", "sheets:files:render", "--operation", "xlsx", "--input", "table=table@1",
          "--output", "book=report.xlsx"]


class Goals(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="trellis goal ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        project(self.root)
        self.entry = [sys.executable, "-IBS", str(TRELLIS), "--host", "codex", "--project", str(self.root)]
        self.config = self.root / ".trellis/config.json"
        self.lists = self.root / "extensions/lists/modules/files"

    def cli(self, *args, expected=0, state=None):
        result = subprocess.run([*self.entry, *args], cwd=self.root, capture_output=True, text=True,
                                input=json.dumps(state) if state else None, timeout=10)
        self.assertEqual(expected, result.returncode, f"{args}: {result.stderr} {result.stdout}")
        return json.loads(result.stdout) if result.stdout else result.stderr

    def start(self, *args):
        created = self.cli("activate", "--persist", "--outcome", "合并清单", *args)
        self.gid = created["goal_id"]
        self.directory = self.root / ".trellis/goals" / self.gid
        self.work = Path(created["workspace"])
        return created

    def step(self, *args, **kwargs):
        return self.cli("--goal", self.gid, *args, **kwargs)

    def sources(self):
        for label in ("a", "b"):
            self.step("add-input", label, self.root / f"{label.upper()}.csv", "--format", "csv/v1")

    def prepare(self, role="member", *args):
        result = self.step("delegate", role, "--responsibility", "核对", "--question", "是否对应？", *args)
        self.assertIn(self.gid, result["call"]["arguments"]["message"])
        return result["assignment"]["assignment_id"]

    def bind(self, key, session):
        self.step("bind", "--assignment", key, "--session-id", session)

    def test_taskless_apps_reconcile_excel_and_provenance(self):
        self.assertEqual({}, self.cli("tasks"))
        self.assertEqual({"sheets", "lists"}, self.cli("discover")["applications"].keys())
        self.assertEqual(["lists:files:merge"], list(self.cli("discover", "lists")["capabilities"]))
        self.assertIn("编号", self.cli("read", "lists:files", "guide")["guide"])
        self.assertIn("保留原始清单", self.cli("describe", "lists:files:merge")["policies"])
        self.cli("describe", "lists:files:internal", expected=2)
        created = self.start("--architecture", "solo")
        self.sources()
        self.step(*RENDER, expected=2)
        self.step(*MERGE)
        self.assertTrue(self.step(*MERGE)["reused"])
        self.step(*MERGE, "--", "changed", expected=2)
        self.step(*RENDER)
        self.assertEqual(["join"], self.step("audit", "lists")["capabilities"]["lists:files:merge"]["evidence"])
        artifacts = self.step("artifacts")["artifacts"]
        self.assertEqual(["a@1", "b@1"], artifacts["table@1"]["sources"])
        self.assertEqual(["table@1"], artifacts["book@1"]["sources"])
        with ZipFile(artifacts["book@1"]["path"]) as workbook:
            self.assertIsNone(workbook.testzip())
            for name in workbook.namelist():
                ElementTree.fromstring(workbook.read(name))
            sheet = ElementTree.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
            rows = [[cell.text for cell in row.findall(".//{*}t")] for row in sheet.findall(".//{*}row")]
        self.assertEqual([["01", "甲", "甲=A:1", "一致"], ["02", "乙", "乙=A:2,B:1", "一致"],
                          ["03", "丙/丁", "丙=A:3 / 丁=B:2", "冲突"]], rows[1:])
        state = self.step("resume")
        self.assertEqual(created["architecture"], state["architecture"])
        self.assertEqual(3, len(state["acceptance"]))
        self.assertFalse(self.step("finish", "--check", expected=1)["ready"])
        for criterion in state["acceptance"]:
            self.step("evidence", criterion, "--basis", "回读工作簿，三编号五来源一冲突", "--ref", "book@1")
        self.assertEqual("complete", self.step("finish", "--deliver", "book@1")["status"])
        self.step("decide", "late change", expected=2)
        self.assertFalse((self.directory / "architecture").exists())

    def test_stale_receipts_inputs_versions_and_default_change(self):
        self.entry.extend(["--available", "offline,local-files,delegation,control"])
        created = self.start("--require", "independent-review")
        self.sources()
        self.step(*MERGE)
        self.step(*RENDER)
        aid = self.prepare("reviewer", "--input", "b@1", "--input", "book@1", "--exclude-session", "author")
        args = ["--assignment", aid, "--session-id"]
        self.step("bind", *args, "author", expected=2)
        self.bind(aid, "review")
        self.step("--as", aid, "work", "list", expected=2)
        self.step("--as", aid, "status", expected=2)
        self.step("--as", aid, *MERGE, expected=2)
        context = self.step("--as", aid, "context")
        self.assertEqual({"b@1", "book@1"}, context["inputs"].keys())
        self.assertNotIn("evidence", context)
        config = json.loads(self.config.read_text())
        config["default_architecture"] = "solo"
        save(self.config, config)
        first = self.gid
        second = self.start()
        self.assertEqual("solo", second["architecture"]["id"])
        self.assertNotEqual(created["architecture"]["instance_id"], second["architecture"]["instance_id"])
        self.step("bind", *args, "foreign", expected=2)
        self.gid = first
        self.assertEqual(created["architecture"], self.step("resume")["architecture"])
        (self.root / "B.csv").write_text("02,乙\n03,戊\n", encoding="utf-8")
        self.step("add-input", "b", "B.csv", "--format", "csv/v1")
        self.step("handoff", *args, "other", "--summary", "late", expected=2)
        reply = ["handoff", *args, "review", "--summary", "late", "--verdict", "accepted"]
        self.assertTrue(self.step(*reply)["stale"])
        self.assertTrue(self.step(*reply)["reused"])
        self.step(*reply, "--summary", "different", expected=2)
        status = self.step("resume")
        self.assertEqual([], status["accepted"])
        self.assertEqual({"table@1", "book@1"}, set(status["stale"]))
        self.assertFalse(self.step("audit", "sheets")["capabilities"]["sheets:files:render"]["verified"])
        self.step("evidence", "合并清单", "--basis", "old", "--receipt", aid, expected=2)
        self.assertEqual("stale", self.step(*MERGE, expected=1)["operation"]["status"])
        self.step("invoke", "sheets:files:render", "--input", "table=a@1", "--output", "book=x", expected=2)
        self.step("invoke", "sheets:files:render", "--input", "table=table@1", "--output", "book=x", expected=2)
        (self.root / "A.csv").write_text("changed")
        self.assertIn("a@1", self.step("resume")["stale"])

    def test_recovery_checks_record_and_never_replays_pending_work(self):
        self.start()
        self.sources()
        self.step(*MERGE)
        state = self.directory / "goal.json"
        data = json.loads(state.read_text())
        op = data["operations"]["join"]
        op.update(status="pending", artifacts=[])
        del data["artifacts"]["table@1"], data["latest"]["table"]
        save(state, data)
        record = self.directory / "operations/join.json"
        content = record.read_bytes()
        record.unlink()
        self.assertEqual(["join"], self.step("resume")["pending_operations"])
        self.assertEqual("pending", self.step(*MERGE, expected=1)["operation"]["status"])
        self.assertFalse(record.exists())
        record.write_bytes(content)
        result = self.step("resume")
        self.assertEqual("table@1", result["current"]["table"])
        self.assertEqual("success", result["operations"]["join"])
        self.assertEqual(1, len((self.directory / "events.jsonl").read_text().splitlines()))
        path = self.lists / "module.json"
        save(path, dict(json.loads(path.read_text()), version="2"))
        self.assertIn("bound version changed", str(self.step("resume")["issues"]))
        self.step(*MERGE, expected=2)

    def test_model_permissions_host_restrictions_and_no_driver_discovery(self):
        self.cli("--available", "offline", "activate", "--persist", "--outcome", "x", "--require", "independent-review",
                 "--user-architecture", "shared-work", expected=2)
        spec = {"schema_version": 1, "title": "Coordinator", "permissions": {"main": ["manage", "delegate"]},
                "driver": "driver.py", "requires": ["delegation"]}
        model = self.root / "models/coordinator"
        save(model / "architecture.json", spec)
        self.assertEqual(["delegation"], self.cli("discover")["architectures"]["coordinator"]["missing"])
        (model / "driver.py").write_text("from trellis.architecture import Driver\nclass Implementation(Driver): pass\n")
        self.cli("--available", "offline", "activate", "--outcome", "x", "--user-architecture", "coordinator", expected=2)
        self.entry.extend(["--available", "offline,local-files,delegation"])
        active = self.start("--architecture", "solo", "--user-architecture", "coordinator")
        self.assertEqual("user", active["architecture"]["chosen_by"])
        self.sources()
        self.assertIn("cannot invoke", self.step(*MERGE, expected=2))
        self.assertFalse(self.step("describe", "lists:files:merge")["callable"])
        self.assertFalse(self.cli("--available", "offline", "describe", "lists:files:merge")["callable"])
        self.assertEqual("model", self.start("--architecture", "solo")["architecture"]["chosen_by"])
        self.sources()
        self.step(*MERGE)
        self.step("delegate", "member", "--responsibility", "r", "--question", "q", expected=2)
        self.step("--revision", "1", "decide", "stale", expected=2)
        self.step("publish", "bad", self.root / "A.csv", "--format", "csv/v1", expected=2)

    def test_public_contract_and_legacy_output_after_removal(self):
        self.start()
        self.sources()
        self.step(*MERGE)
        (self.lists / "tool.py").unlink()
        audit = self.cli("audit", "lists", expected=1)
        self.assertEqual(["lists:files:merge"], audit["unavailable"])
        self.assertEqual([], audit["missing"])
        (self.lists / "guide.md").unlink()
        self.assertEqual(["lists:files:merge"], self.cli("audit", "lists", expected=1)["missing"])
        package = self.root / "portable/trellis"
        shutil.copytree(TRELLIS, package, ignore=shutil.ignore_patterns(".git", "tests", "__pycache__", "shared-work"))
        self.entry[2] = str(package)
        self.assertEqual("table@1", self.step("artifacts")["latest"]["table"])
        self.step("resume", expected=2)

    def test_ephemeral_goal_and_native_host_boundary(self):
        data = self.cli("activate", "--outcome", "check", "--architecture", "solo")
        self.assertFalse((self.root / ".trellis/goals").exists())
        data = self.cli("--goal", "-", "evidence", "check", "--basis", "reviewed", state=data)
        data = self.cli("--goal", "-", "finish", state=data)
        self.assertTrue(data["ready"])
        self.assertFalse((self.root / ".trellis/goals").exists())
        self.start()
        self.assertEqual("goals__create_goal", self.step("native", "create")["call"]["tool"])
        self.step("native", "bind", "--id", "test-thread")
        self.step("native", "complete", "--id", "test-thread", expected=2)
        self.step("evidence", "合并清单", "--basis", "checked")
        self.step("finish")
        self.step("native", "complete", "--id", "another", expected=2)
        self.assertEqual({"status": "complete"}, self.step("native", "complete", "--id", "test-thread")["call"]["arguments"])

    def test_adapter_support_is_not_a_native_tool_receipt(self):
        catalog = self.cli("discover")
        self.assertEqual(["control", "delegation", "native-goal"], catalog["unconfirmed"])
        self.assertNotIn("delegation", catalog["available"])
        self.assertEqual("caller_reported", catalog["native_tools"]["identity"])
        error = self.cli("activate", "--outcome", "review", "--require", "independent-review", "--persist", expected=2)
        self.assertIn("unconfirmed host features", error)
        current = self.cli("--available", "offline,delegation", "discover")
        self.assertEqual(["delegation", "offline"], current["available"])
        self.assertEqual([], current["unconfirmed"])
        self.start()
        request = self.step("delegate", "member", "--question", "Check a draft", "--responsibility", "edit")
        self.assertEqual("proposal", request["call"]["execution"])
        key = request["assignment"]["assignment_id"]
        self.assertIsNone(self.step("status")["pending_assignments"][key])
        self.step("handoff", "--assignment", key, "--session-id", "unbound", "--summary", "done", expected=2)
        self.bind(key, "test-session")
        proposal = self.step("session", "interrupt", "--assignment", key)
        self.assertEqual("proposal", proposal["call"]["execution"])
        self.assertEqual("test-session", self.step("resume", "--no-live-sessions")["pending_assignments"][key])
        self.assertEqual([], self.step("status")["accepted"])

    def test_network_effect_is_descriptive(self):
        catalog_path = self.lists / "local.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        item = catalog["capabilities"][0]
        item["effect"] = "network-active"
        save(catalog_path, catalog)
        description = self.cli("describe", "lists:files:merge")
        self.assertEqual("network-active", description["effect"])
        self.assertTrue(description["callable"])

        self.entry.extend(["--available", "offline,local-files"])
        self.start("--architecture", "solo")
        self.sources()
        self.assertEqual("success", self.step(*MERGE)["operation"]["status"])
        self.assertEqual([], self.step("resume")["issues"])
        self.assertEqual(["lists:files:merge"], self.step("audit", "lists")["verified"])

        item["requires"] = ["delegation"]
        save(catalog_path, catalog)
        self.assertIn("delegation", self.cli("describe", "lists:files:merge")["reason"])

    def test_replacement_host_runs_the_same_goal_interface(self):
        package = self.root / "bundle/trellis"
        shutil.copytree(TRELLIS, package, ignore=shutil.ignore_patterns(".git", "codex", "tests", "__pycache__"))
        host = package / "hosts/desk"
        host.mkdir()
        (host / "adapter.py").write_text(
            "def spawn(request):\n    return {'tool':'ask', 'arguments': {'question':request['question']}}\n")
        self.entry[2] = str(package)
        self.entry[4] = "desk"
        self.assertNotIn("native-goal", self.cli("discover")["available"])
        self.start()
        self.sources()
        self.step(*MERGE)
        self.step("native", "get", expected=2)
        request = self.step("delegate", "member", "--question", "OK?", "--responsibility", "edit")
        self.assertEqual("ask", request["call"]["tool"])
        member = request["assignment"]["assignment_id"]
        self.bind(member, "desk-child")
        self.step("handoff", "--assignment", member, "--session-id", "desk-child", "--summary", "checked")
        self.entry[2] = str(TRELLIS)
        self.entry[4] = "codex"
        self.step("resume", expected=2)

    def test_assigned_scope_automatic_id_and_bounded_delegation(self):
        cfg = json.loads(self.config.read_text())
        cfg.update(settings={"shared-work": {"max_members": 2, "member_delegation": True}})
        save(self.config, cfg)
        self.start()
        self.sources()
        first = self.prepare("member", "--input", "a@1", "--input", "b@1", "--capability", "lists:files:merge",
                             "--output-dir", "first", "--constraint", "only chapter 1")
        self.bind(first, "first")
        actor = ["--as", first]
        fact = self.step(*actor, "coord", "facts", "add", "checked", "--source-agent", "main", "--json")
        self.assertEqual(first, fact["source_agent"])
        self.step(*actor, "read", "sheets:files", "guide", expected=2)
        self.step(*actor, *MERGE[:-1], "table=../out", expected=2)
        self.step(*actor, *RENDER, expected=2)
        result = self.step(*actor, *MERGE[:2], *MERGE[4:])
        op = result["operation"]["operation_id"]
        self.assertTrue(self.step(*actor, *MERGE[:3], op, *MERGE[4:])["reused"])
        self.assertTrue((self.work / "first/merged.json").is_file())
        second = self.step(*actor, "delegate", "reviewer", "--question", "ok?", "--responsibility", "review",
                           "--input", "table@1")["assignment"]
        self.assertIn("only chapter 1", second["constraints"])
        self.assertEqual(first, second["parent"])
        self.step(*actor, "bind", "--assignment", second["assignment_id"], "--session-id", "second")
        self.assertEqual(["second"], self.step("resume", "--live-session", "first")["unconfirmed_sessions"])
        self.assertIn("capacity", self.step("delegate", "member", "--question", "q", "--responsibility", "r", expected=2))

    def test_predefined_task_shares_public_receipt_and_cannot_skip_ports(self):
        path = self.lists / "module.json"
        config = json.loads(path.read_text())
        config.update(tasks={"tidy": {"title": "整理", "tools": ["merge"]}}, entry="guide.md")
        save(path, config)
        self.start()
        self.sources()
        args = ["run", "lists:files:tidy", "--run-dir", "logs"]
        self.step(*args, "merge", expected=2)
        self.step(*args, *MERGE[2:], "merge")
        audit = self.step("audit", "lists")
        self.assertEqual(["join"], audit["capabilities"]["lists:files:merge"]["evidence"])
        self.assertEqual([], self.step("resume")["issues"])

    def test_independent_review_must_cover_delivered_version(self):
        self.entry.extend(["--available", "offline,local-files,delegation"])
        self.start("--require", "independent-review")
        self.sources()
        for ref in ("a@1", "b@1"):
            member = self.prepare("reviewer", "--input", ref)
            self.bind(member, ref)
            args = ["handoff", "--assignment", member, "--session-id", ref, "--summary", "checked", "--verdict", "accepted"]
            self.step(*args)
            if ref == "a@1":
                self.step("evidence", "合并清单", "--basis", "checked", "--ref", "b@1")
                self.step("finish", "--deliver", "b@1", expected=1)
        result = self.step("finish", "--deliver", "b@1")
        self.assertEqual("complete", result["status"])
        self.assertEqual(result["revision"], self.step(*args)["revision"])

    def test_required_implementation_and_independent_review_need_distinct_receipts(self):
        self.entry.extend(["--available", "offline,local-files,delegation,control"])
        created = self.start("--require", "delegation", "--require", "independent-review")
        self.assertEqual(["delegation", "independent-review"], created["required_features"])
        self.sources()
        self.step("evidence", "合并清单", "--basis", "checked", "--ref", "a@1")
        finish = ["finish", "--check", "--deliver", "a@1"]
        missing = self.step(*finish, expected=1)["gaps"]
        self.assertEqual(2, len(missing))
        member = self.prepare("member", "--input", "a@1")
        self.bind(member, "author")
        self.step("handoff", "--assignment", member, "--session-id", "author", "--summary", "整理完成",
                  "--verdict", "accepted")
        self.assertIn("independent-review", self.step(*finish, expected=1)["gaps"][0])
        reviewer = self.prepare("reviewer", "--input", "a@1")
        self.step("bind", "--assignment", reviewer, "--session-id", "author", expected=2)
        self.bind(reviewer, "checker")
        self.step("handoff", "--assignment", reviewer, "--session-id", "checker", "--summary", "核对通过",
                  "--verdict", "accepted")
        self.assertTrue(self.step(*finish)["ready"])

    def test_manual_publication_and_updated_evidence(self):
        self.start()
        self.sources()
        self.work.mkdir(parents=True)
        for n in (1, 2):
            (self.work / str(n)).write_text("copy")
            self.step("publish", "notes", str(n), "--format", "text/v1", "--source", "a@1")
            if n == 1:
                self.step("evidence", "合并清单", "--basis", "checked", "--ref", "notes@1")
        self.step("finish", "--deliver", "notes@2", expected=1)
        self.step("block", "awaiting clarification")
        self.step("publish", "more", "1", "--format", "text/v1", expected=2)
        self.assertEqual("active", self.step("resume")["status"])
        self.step("evidence", "合并清单", "--basis", "checked", "--ref", "notes@2")
        self.assertTrue(self.step("finish", "--deliver", "notes@2")["ready"])

    def test_delegated_work_only_members_produce_deliverables(self):
        self.cli("activate", "--outcome", "x", "--architecture", "delegated-work", "--persist", expected=2)
        self.entry.extend(["--available", "offline,local-files,delegation,control"])
        goal = self.start("--architecture", "delegated-work", "--require", "independent-review")
        self.assertEqual(["delegation", "independent-review"], goal["required_features"])
        self.assertFalse({"invoke", "export", "publish"}.intersection(goal["actions"]))
        self.sources()
        self.assertIn("main cannot invoke", self.step(*MERGE, expected=2))
        self.assertIn("main cannot publish", self.step("publish", "fake", "a", "--format", "text/v1", expected=2))
        self.assertFalse(self.step("describe", "lists:files:merge")["callable"])
        audit = self.step("audit", "lists")
        self.assertEqual(["member"], audit["capabilities"]["lists:files:merge"]["via_roles"])
        self.assertEqual([], audit["verified"])
        first = self.prepare("member", "--input", "a@1", "--input", "b@1", "--output-dir", "writer",
                             "--capability", "lists:files:merge", "--capability", "sheets:files:render")
        self.bind(first, "editor")
        self.assertTrue(self.step("--as", first, "describe", "lists:files:merge")["callable"])
        self.step("--as", first, *MERGE)
        self.step("--as", first, *RENDER)
        self.step("handoff", "--assignment", first, "--session-id", "editor", "--summary", "written", "--verdict", "accepted")
        for criterion in self.step("status")["acceptance"]:
            self.step("evidence", criterion, "--basis", "read back", "--ref", "book@1")
        self.step("finish", "--deliver", "book@1", expected=1)
        review = self.prepare("reviewer", "--input", "book@1", "--input", "a@1")
        self.bind(review, "reader")
        self.step("handoff", "--assignment", review, "--session-id", "reader", "--summary", "checked", "--verdict", "accepted")
        self.assertIn("--deliver", str(self.step("finish", "--check", expected=1)["gaps"]))
        wrong = self.step("finish", "--deliver", "a@1", expected=1)
        self.assertIn("produced by an accepted member", str(wrong["gaps"]))
        self.assertTrue(self.step("finish", "--deliver", "book@1")["ready"])

    def test_shared_board_concurrency_release_and_cancellation(self):
        self.start()
        member = self.prepare()
        self.bind(member, "child")
        self.assertNotIn("delegate", self.step("--as", member, "context")["actions"])
        self.step("--as", member, "delegate", "member", "--responsibility", "r", "--question", "q", expected=2)
        item = self.step("work", "offer", "check")["work"]["item"]
        cmd = [*self.entry, "--goal", self.gid, "--as", member, "work", "claim", item]
        processes = [subprocess.Popen(cmd, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        for process in processes:
            process.communicate(timeout=10)
        self.assertEqual([0, 2], sorted(p.returncode for p in processes))
        self.step("--as", member, "work", "message", "main", "need help")
        events = self.step("work", "list", "--since", "2")["work"]["events"]
        self.assertEqual("need help", events[0]["text"])
        challenge = self.step("--as", member, "work", "challenge", "disputed")["work"]["item"]
        self.step("--as", member, "work", "resolve", challenge, "self", expected=2)
        self.step("handoff", "--assignment", member, "--session-id", "child", "--summary", "partial")
        self.assertEqual("open", self.step("work", "list")["work"]["items"][item]["state"])
        self.assertIn("unresolved challenge", str(self.step("finish", "--check", expected=1)["gaps"]))
        self.step("work", "resolve", challenge, "checked")
        fact = self.step("coord", "facts", "add", "title", "--status", "open", "--json")
        self.assertEqual([fact], self.step("coord", "questions"))
        original = self.gid
        self.start()
        self.assertEqual([], self.step("coord", "questions"))
        self.assertEqual({}, self.step("work", "list")["work"]["items"])
        self.gid = original
        key = self.prepare()
        self.bind(key, "another")
        self.assertEqual("cancelling", self.step("cancel", "stop")["status"])
        self.step("work", "offer", "late", expected=2)
        self.step("withdraw", "--assignment", key, "--session-id", "another", "--reason", "checked termination")
        self.assertEqual("cancelled", self.step("cancel", "confirmed")["status"])
