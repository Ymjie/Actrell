"""The generated app must work through public CLI commands with no repository-specific paths."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


TRELLIS = Path(__file__).resolve().parents[1]


class AppContract(unittest.TestCase):
    def setUp(self):
        store = TemporaryDirectory(prefix="public app ")
        self.addCleanup(store.cleanup)
        self.project = Path(store.name).resolve()
        self.app = self.project / "apps/press"
        self.module = self.app / "modules/articles"
        self.execute("init-app", "press", "--module", "articles")

    def execute(self, *args, expected=0):
        cli = [sys.executable, "-IBS", str(TRELLIS), "--project", str(self.project)]
        response = subprocess.run([*cli, *args], cwd=self.project, text=True, capture_output=True, timeout=10)
        self.assertEqual(expected, response.returncode, response.stderr + response.stdout)
        return json.loads(response.stdout) if response.stdout else response.stderr

    def host(self, *args, **options):
        return self.execute("--host", "codex", *args, **options)

    def test_starter_is_executable_and_safe_to_retry(self):
        self.execute("init-app", "press", expected=2)
        self.execute("init-app", "../outside", expected=2)
        self.assertFalse((self.project / "outside").exists())
        self.assertTrue(self.execute("--app", self.app, "--architecture", "solo", "check", "--strict")["ok"])
        cap = "press:articles:count-lines"
        info = self.host("describe", cap)
        alias = info["formats"][info["input"]["document"]]
        self.assertIn("text/v1", self.host("read", cap, alias)[alias])
        self.assertEqual({}, self.host("discover", "press")["tasks"])
        goal = self.host("activate", "--outcome", "统计", "--architecture", "solo", "--persist")
        prefix = ["--goal", goal["goal_id"]]
        (self.project / "source.txt").write_text("甲\n\n乙\n", encoding="utf-8")
        self.host(*prefix, "add-input", "note", "source.txt", "--format", "text/v1")
        self.host(*prefix, "invoke", cap, "--input", "document=note@1", "--output", "result=lines.json")
        self.assertEqual({"lines": 3}, json.loads((Path(goal["workspace"]) / "lines.json").read_text()))
        self.assertEqual([cap], self.host(*prefix, "audit", "press")["verified"])

    def test_format_contracts_and_task_material_scope(self):
        path = self.module / "module.json"
        config = json.loads(path.read_text())
        config["entry"] = "entry.md"
        (self.module / "entry.md").write_text("Count lines.")
        config["tasks"] = {"summary": {"title": "Summary", "tools": ["count-lines"]}}
        path.write_text(json.dumps(config))
        settings = self.project / ".trellis/config.json"
        settings.parent.mkdir(exist_ok=True)
        settings.write_text(json.dumps({"default_architecture": "solo"}))
        task = "press:articles:summary"
        self.assertIn("formats", self.host("context", task)["materials"])
        self.assertEqual(self.host("read", "press:articles", "formats"), self.host("read", task, "formats"))
        self.host("read", "press:articles:unpublished", "formats", expected=2)
        self.host("read", task, "scripts/count.py", expected=2)
        config["formats"].pop("text/v1")
        path.write_text(json.dumps(config))
        check = ["--app", self.app, "--architecture", "shared-work", "check"]
        self.assertTrue(self.execute(*check)["ok"])
        result = self.execute(*check, "--strict", expected=1)
        self.assertIn("count-lines.input.document", result["issues"]["articles"])

    def test_strict_mode_rejects_legacy_architecture_and_missing_scope(self):
        path = self.app / "application.json"
        config = json.loads(path.read_text())
        config["architecture"] = "solo"
        path.write_text(json.dumps(config))
        catalog = self.module / "capabilities/public.json"
        data = json.loads(catalog.read_text())
        data["capabilities"][0].pop("acceptance")
        catalog.write_text(json.dumps(data))
        result = self.execute("--app", self.app, "check", "--strict", expected=1)
        self.assertIn("architecture", result["issues"]["application.json"])
        self.assertIn("acceptance", result["issues"]["articles"])
