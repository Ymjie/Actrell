"""Exercise only the portable host interface, with fresh non-project modules."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


TRELLIS = Path(__file__).resolve().parents[1]


class ProjectEntryTest(unittest.TestCase):
    def test_only_trellis_is_registered_for_codex(self) -> None:
        skills = TRELLIS.parent / ".agents/skills"
        if not (TRELLIS.parent / "bin/trellis").exists():
            self.skipTest("project registration is checked in the host installation")
        self.assertEqual(["trellis"], [path.name for path in skills.iterdir() if path.is_dir()])
        self.assertTrue((skills / "trellis/SKILL.md").samefile(TRELLIS / "hosts/codex/SKILL.md"))

    def test_codex_entry_and_guides_use_the_public_call_contract(self) -> None:
        root = TRELLIS / "hosts/codex"
        entry = (root / "SKILL.md").read_text(encoding="utf-8")
        results = (root / "references/results.md").read_text(encoding="utf-8")
        sessions = (root / "references/sessions.md").read_text(encoding="utf-8")
        for field in ("request_schema", "--request", "operation.outputs"):
            self.assertIn(field, entry)
            self.assertIn(field, results)
        self.assertIn("interfaces", sessions)


class HostInterfaceTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory(prefix="trellis portable ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        shutil.copytree(TRELLIS, self.root / "trellis", ignore=shutil.ignore_patterns(".git", "__pycache__", "tests"))
        self.architectures = self.root / "trellis/architectures"
        self.app = self.root / "apps/publishing"
        self.app.mkdir(parents=True)
        self.app_config = {
            "schema_version": 1, "id": "publishing", "modules": "extensions",
            "architecture": "shared-work",
        }
        (self.app / "application.json").write_text(json.dumps(self.app_config), encoding="utf-8")
        self.modules = self.app / "extensions"
        self.editor = self.modules / "editorial"
        self.editor.mkdir(parents=True)
        self.run_dir = self.root / "work"
        self.file = self.root / "chapter.txt"
        self.file.write_text("two words", encoding="utf-8")
        (self.editor / "instructions.md").write_text("Proofread one chapter.", encoding="utf-8")
        (self.editor / "style.md").write_text("Review house style.", encoding="utf-8")
        self.config = {
            "schema_version": 1,
            "entry": "instructions.md",
            "roles": {"reader": "architecture:verifier", "editor": "style.md"},
            "tasks": {
                "proof": {"title": "Proofread", "roles": ["editor", "reader"]},
                "count": {"title": "Count words", "catalogs": ["tools.json"], "roles": []},
            },
        }
        self.tool = {
            "id": "count", "title": "Word count", "effect": "offline",
            "summary": "Count words in one file.", "questions": ["How many words?"],
            "limits": "Whitespace-separated words only.", "default_timeout_seconds": 5,
            "argv": ["{python}", "{root}/count.py"],
        }
        self.save_config()
        self.save_tools()
        (self.editor / "count.py").write_text(
            "from pathlib import Path\nimport sys\n"
            "print(len(Path(sys.argv[1]).read_text().split()))\n", encoding="utf-8",
        )

    def save_config(self) -> None:
        (self.editor / "module.json").write_text(json.dumps(self.config), encoding="utf-8")

    def save_tools(self) -> None:
        data = {"schema_version": 1, "capabilities": [self.tool]}
        (self.editor / "tools.json").write_text(json.dumps(data), encoding="utf-8")

    def cli(self, *args, stdin=None, expected=0, host=None):
        selection = ["--host", host] if host else ["--app", str(self.app)]
        result = subprocess.run(
            [sys.executable, "-IBS", str(self.root / "trellis"), *selection, *args],
            input=json.dumps(stdin) if stdin is not None else None,
            text=True, capture_output=True, cwd=self.root, timeout=10,
        )
        self.assertEqual(expected, result.returncode, result.stderr + result.stdout)
        return json.loads(result.stdout) if result.stdout else result.stderr

    def codex(self, *args, **options):
        return self.cli(*args, host="codex", **options)

    def test_discovery_does_not_load_unrelated_drivers(self) -> None:
        second = self.app.with_name("another")
        shutil.copytree(self.app, second)
        spec = dict(self.app_config, id="another", architecture="absent")
        (second / "application.json").write_text(json.dumps(spec), encoding="utf-8")
        self.assertIn("publishing:editorial:proof", self.codex("tasks"))
        self.codex("context", "another:editorial:proof", expected=2)
        view = self.codex("context", "publishing:editorial:proof")
        self.assertNotIn("protocol", view["instructions"])
        self.assertIn("protocol", view["materials"])
        self.assertTrue(self.codex("read", view["id"], "protocol")["protocol"])

    def test_host_discovers_tasks_and_receives_content_without_resolving_app_paths(self) -> None:
        task = "publishing:editorial:proof"
        self.config["tasks"]["proof"].update(guide="style.md", resources=["layout.bin"])
        self.save_config()
        (self.editor / "instructions.md").write_text(
            "---\nname: internal\n---\nCheck [style](style.md), [notes](../private.md) and [examples](https://example.org/book.md).",
            encoding="utf-8",
        )
        (self.editor / "layout.bin").write_bytes(b"\xff\x00\x01")
        self.app.rename(self.app.with_name("renamed-directory"))
        self.assertEqual("Proofread", self.codex("tasks")[task])
        view = self.codex("context", task, "--role", "editor")
        self.assertNotIn(str(self.root), json.dumps(view))
        self.assertEqual("Check style (`guide`), notes and [examples](https://example.org/book.md).",
                         view["instructions"]["entry"])
        self.assertEqual("Review house style.", view["instructions"]["role"])
        self.assertEqual({"guide": "Review house style."}, self.codex("read", task, "guide"))
        self.assertEqual({"resource-1": "layout.bin"}, view["resources"])
        self.codex("read", task, "../application.json", expected=2)
        self.codex("read", task, "resource-1", expected=2)
        self.codex("context", "../publishing:editorial:proof", expected=2)
        self.codex("--app", self.app, "tasks", expected=2)
        copy = self.run_dir / "copy.bin"
        args = ["export", task, "resource-1", "--to", copy]
        self.assertEqual(str(copy), self.codex(*args)["path"])
        self.assertEqual(b"\xff\x00\x01", copy.read_bytes())
        copy.write_bytes(b"modified")
        self.codex(*args, expected=2)
        self.assertEqual(b"modified", copy.read_bytes())

    def test_host_runs_only_published_tools_and_selected_architecture_commands(self) -> None:
        task = "publishing:editorial:count"
        tools = self.codex("list", task)
        self.assertEqual(["count"], [tool["id"] for tool in tools])
        self.assertNotIn("argv", tools[0])
        args = ["--run-dir", self.run_dir, "count", "--", self.file]
        self.codex("run", "publishing:editorial:proof", *args, expected=2)
        self.assertFalse(self.run_dir.exists())
        result = self.codex("run", task, *args)
        self.assertNotIn(str(self.app), json.dumps(result))
        self.assertEqual("2", Path(result["stdout_path"]).read_text().strip())
        graph = self.run_dir / ".trellis/facts.jsonl"
        fact = self.codex("command", task, "facts", "--", "--file", graph, "add", "Draft", "--status", "open", "--json")
        self.assertEqual([fact], self.codex("command", task, "questions", "--run-dir", self.run_dir))
        self.codex("command", task, "unknown", expected=2)

    def test_codex_delegation_binds_native_target_and_checks_response_origin(self) -> None:
        task = "publishing:editorial:proof"
        prepared = self.codex("assignment", task, "reader", "--question", "Ready?", "--input", self.file,
                              "--constraint", "Check only spelling", "--exclude-session", "author")
        call = prepared["call"]
        self.assertEqual("functions.collaboration__spawn_agent", call["tool"])
        self.assertEqual("none", call["arguments"]["fork_turns"])
        self.assertRegex(call["arguments"]["task_name"], r"^[a-z0-9_]+$")
        message = call["arguments"]["message"]
        self.assertIn(f"bin/trellis --host codex context {task} --role reader", message)
        self.assertIn("Check only spelling", message)
        self.assertIn(str(self.file), message)
        self.assertNotIn(str(self.app), json.dumps(prepared))
        self.assertEqual(task, prepared["task_id"])
        self.assertNotIn("module", prepared)
        self.assertNotIn("application", prepared)
        self.assertNotIn("session_id", prepared)
        reply = ["handoff", "--summary", "Looks good", "--session-id"]
        self.codex(*reply, "child", stdin=prepared, expected=2)
        self.codex("bind", "--session-id", "author", stdin=prepared, expected=2)
        bound = self.codex("bind", "--session-id", "child", stdin=prepared)
        self.assertNotIn("call", bound)
        self.codex("bind", "--session-id", "stranger", stdin=bound, expected=2)
        self.codex(*reply, "stranger", stdin=bound, expected=2)
        self.codex(*reply, "child", "--artifact", self.file, stdin=bound, expected=2)
        for action, tool in [("message", "send_message"), ("followup", "followup_task")]:
            result = self.codex("session", action, "--message", "One more detail", stdin=bound)
            self.assertEqual(f"functions.collaboration__{tool}", result["tool"])
            self.assertEqual({"target": "child", "message": "One more detail"}, result["arguments"])
        self.assertEqual({"target": "child"}, self.codex("session", "interrupt", stdin=bound)["arguments"])
        self.assertEqual({}, self.codex("session", "list", stdin=bound)["arguments"])
        wait = self.codex("session", "wait", "--timeout-ms", "20000", stdin=bound)
        self.assertEqual({"timeout_ms": 20000}, wait["arguments"])
        self.codex("session", "wait", "--timeout-ms", "1", stdin=bound, expected=2)
        accepted = self.codex(*reply, "child", stdin=bound)
        self.assertEqual(prepared["assignment_id"], accepted["assignment_id"])
        self.assertEqual(task, accepted["task_id"])
        self.assertNotIn("module", accepted)
        self.assertEqual("child", accepted["session_id"])
        self.assertFalse(self.run_dir.exists())

    def test_another_host_uses_the_same_task_without_codex(self) -> None:
        task = "publishing:editorial:proof"
        args = ["assignment", task, "reader", "--question", "Ready?"]
        original = self.codex(*args)
        folder = self.root / "trellis/hosts"
        shutil.rmtree(folder / "codex")
        (folder / "desk").mkdir()
        (folder / "desk/adapter.py").write_text(
            "def spawn(request):\n    return {'tool': 'ask', 'arguments': {'text': request['question']}}\n",
            encoding="utf-8",
        )
        self.assertEqual(["desk"], self.cli("hosts"))
        self.codex("tasks", expected=2)
        self.cli("bind", "--session-id", "reader", host="desk", stdin=original, expected=2)
        prepared = self.cli(*args, host="desk")
        self.assertEqual({"tool": "ask", "arguments": {"text": "Ready?"}}, prepared["call"])
        bound = self.cli("bind", "--session-id", "reader", host="desk", stdin=prepared)
        self.cli("session", "wait", host="desk", stdin=bound, expected=2)
        result = self.cli("handoff", "--session-id", "reader", "--summary", "Ready", host="desk", stdin=bound)
        self.assertEqual("desk", result["host"])

    def test_prompt_only_task_needs_no_tool_or_other_task_resources(self) -> None:
        (self.editor / "tools.json").unlink()
        self.assertEqual(["editorial"], self.cli("modules"))
        context = self.cli("context", "editorial", "proof")
        self.assertEqual([], context["tools"])
        self.assertNotIn("role_file", context)
        editor = self.cli("context", "editorial", "proof", "--role", "editor")
        self.assertEqual(self.editor / "style.md", Path(editor["role_file"]))
        self.assertIn("editorial", self.cli("check", expected=1)["issues"])
        self.assertFalse(self.run_dir.exists())

    def test_same_tool_name_is_scoped_to_task_and_module(self) -> None:
        translation = self.modules / "translation"
        shutil.copytree(self.editor, translation)
        (translation / "count.py").write_text("print('translation')\n", encoding="utf-8")
        self.assertTrue(self.cli("check")["ok"])
        self.cli("run", "editorial", "proof", "--run-dir", self.run_dir, "count", expected=2)
        self.assertFalse(self.run_dir.exists())
        for name, output in [("editorial", "2"), ("translation", "translation")]:
            result = self.cli("run", name, "count", "--run-dir", self.run_dir, "count", "--", self.file)
            self.assertEqual(output, Path(result["stdout_path"]).read_text().strip())
            saved = json.loads(Path(result["operation_path"]).read_text())
            self.assertEqual((name, "count"), (saved["module"], saved["task"]))
        events = (self.run_dir / "events.jsonl").read_text().splitlines()
        self.assertEqual(
            ["publishing:editorial:count:count", "publishing:translation:count:count"],
            [json.loads(line)["tool"] for line in events],
        )

    def test_session_exclusions_and_read_only_handoff(self) -> None:
        request = self.cli(
            "assignment", "editorial", "proof", "reader", "--question", "Consistent?",
            "--input", self.file, "--exclude-session", "author",
        )
        self.assertEqual("verifier.md", Path(request["role_file"]).name)
        reply = ["handoff", "--summary", "Two words", "--session-id"]
        self.cli(*reply, "author", stdin=request, expected=2)
        self.cli(*reply, "reader", "--artifact", self.file, stdin=request, expected=2)
        accepted = self.cli(*reply, "reader", stdin=request)
        self.assertEqual(request["assignment_id"], accepted["assignment_id"])
        self.assertFalse(self.run_dir.exists())

    def test_artifact_must_exist_inside_assigned_directory(self) -> None:
        request = self.cli(
            "assignment", "editorial", "proof", "editor", "--question", "Check title",
            "--output-dir", self.run_dir,
        )
        self.run_dir.mkdir()
        (self.run_dir / "escape").symlink_to(self.file)
        reply = ["handoff", "--session-id", "copyeditor", "--summary", "Reviewed", "--artifact"]
        for path in ["escape", "missing.md", "../chapter.txt"]:
            self.cli(*reply, path, stdin=request, expected=2)
        output = self.run_dir / "notes.md"
        output.write_text("One comment", encoding="utf-8")
        self.assertEqual([str(output)], self.cli(*reply, output.name, stdin=request)["artifacts"])

    def test_collisions_and_invalid_role_references_are_rejected(self) -> None:
        self.config["tasks"]["count"]["catalogs"].append("tools.json")
        self.save_config()
        self.assertIn("duplicate capability", self.cli("check", expected=1)["issues"]["editorial"])
        self.config["tasks"]["count"]["catalogs"].pop()
        self.config["roles"]["editor"] = "../../chapter.txt"
        self.save_config()
        self.cli("check", expected=1)
        self.cli("context", "editorial", "count", "--role", "reader", expected=2)

    def test_facts_and_questions_share_saved_state(self) -> None:
        graph = self.run_dir / ".trellis" / "facts.jsonl"
        fact = self.cli("facts", "--file", graph, "add", "Missing title", "--status", "open", "--json")
        self.assertEqual([fact], self.cli("questions", "--run-dir", self.run_dir))

    def test_hidden_tool_cannot_be_run_by_name(self) -> None:
        self.config["tasks"]["count"]["tools"] = []
        self.save_config()
        self.assertEqual([], self.cli("list", "editorial", "count"))
        self.cli("run", "editorial", "count", "--run-dir", self.run_dir, "count", expected=2)
        self.assertFalse(self.run_dir.exists())

    def test_check_catches_a_missing_shared_guide(self) -> None:
        guide = self.architectures / "shared-work/handoff.md"
        guide.unlink()
        result = self.cli("check", expected=2)
        self.assertIn(guide.name, result)

    def test_another_architecture_changes_assignment_rules_without_editing_modules(self) -> None:
        args = ["assignment", "editorial", "proof", "reader", "--question", "Ready?"]
        shared = self.cli(*args)
        public_args = ["assignment", "publishing:editorial:proof", "reader", "--question", "Ready?"]
        old_request = self.codex(*public_args)
        self.assertEqual("append-only", shared["coordination"]["sharing"])
        second = self.architectures / "peer-review"
        second.mkdir()
        (second / "reader.md").write_text("Review one draft in isolation.", encoding="utf-8")
        spec = {
            "schema_version": 1, "title": "Peer review", "roles": {"verifier": "reader.md"},
            "driver": "driver.py",
        }
        (second / "architecture.json").write_text(json.dumps(spec), encoding="utf-8")
        (second / "driver.py").write_text(
            "from trellis.architecture import Driver\n"
            "class Implementation(Driver):\n"
            "    def prepare(self, request):\n"
            "        return {'review': 'independent'}\n"
            "    def validate(self, request, reply):\n"
            "        if not reply['summary'].startswith('Verdict:'):\n"
            "            raise ValueError('missing verdict')\n",
            encoding="utf-8",
        )
        self.assertEqual(["delegated-work", "peer-review", "shared-work", "solo"], self.cli("architectures"))
        request = self.cli("--architecture", "peer-review", *args)
        self.assertEqual({"review": "independent"}, request["coordination"])
        self.assertEqual(second / "reader.md", Path(request["role_file"]))
        self.assertNotIn("handoff", request)
        self.assertEqual("shared-work", self.cli("check")["architecture"])
        self.app_config["architecture"] = "peer-review"
        (self.app / "application.json").write_text(json.dumps(self.app_config), encoding="utf-8")
        shutil.rmtree(self.architectures / "shared-work")
        self.assertTrue(self.cli("check")["ok"])
        self.cli("facts", "list", expected=2)
        self.codex("bind", "--session-id", "reader", stdin=old_request, expected=2)
        self.codex("command", "publishing:editorial:proof", "facts", expected=2)
        prepared = self.codex(*public_args)
        self.assertEqual({"review": "independent"}, prepared["coordination"])
        bound = self.codex("bind", "--session-id", "reader", stdin=prepared)
        reply = ["handoff", "--session-id", "reader", "--summary"]
        self.assertIn("missing verdict", self.codex(*reply, "ready", stdin=bound, expected=2))
        self.assertEqual("peer-review", self.codex(*reply, "Verdict: ready", stdin=bound)["architecture"])
        self.cli(*reply, "Verdict: ready", stdin=shared, expected=2)
        self.assertIn("missing verdict", self.cli(*reply, "ready", stdin=request, expected=2))
        self.assertEqual("peer-review", self.cli(*reply, "Verdict: ready", stdin=request)["architecture"])

    def test_architecture_without_roles_or_driver(self) -> None:
        second = self.architectures / "minimal"
        second.mkdir()
        (second / "architecture.json").write_text('{"schema_version":1,"title":"Solo"}', encoding="utf-8")
        self.config.pop("roles")
        self.config["tasks"]["proof"].pop("roles")
        self.save_config()
        args = ["--architecture", "minimal"]
        self.assertTrue(self.cli(*args, "check")["ok"])
        self.assertEqual([], self.cli(*args, "context", "editorial", "proof")["roles"])
        self.cli(*args, "questions", "--run-dir", self.run_dir, expected=2)
