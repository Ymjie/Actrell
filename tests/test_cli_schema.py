"""Work, stage and identity independently scope command discovery."""

import subprocess

from cli_fixture import CLI, ProjectCase

from trellis import Actor, ExecutionOptions, InvalidRequest, Project, Request, Runtime
from trellis.hosts import Host


class SchemaCommands(ProjectCase):
    def setUp(self):
        super().setUp()
        project = Project(self.root)
        self.runtime = Runtime(project)
        self.main = Actor(Host("codex", project).environment)

    def help_for(self, *args, entry=None):
        command = [*(entry or self.entry), *args, "--help"]
        result = subprocess.run(command, text=True, capture_output=True, check=True, timeout=10)
        return {line.split()[0] for line in result.stdout.splitlines() if line.startswith("    ") and line[4:5].isalpha()}

    def test_cli_and_python_commands_are_owned_by_each_architecture(self):
        self.assertEqual(self.help_for(), {"hosts", "architectures", "discover", "activate"})
        team = {"team", "delegate", "baseline", "grant-input", "review", "receipts"}
        shared = {"board", "note", "facts", "add-fact"}
        for model, actions in [("solo", set()), ("delegated-work", team), ("shared-work", team | shared)]:
            with self.subTest(model=model):
                self.start(model)
                handle = self.runtime.open(self.work_id, actor=self.main)
                schemas = handle.command_schemas()
                self.assertNotIn("host:launch", schemas)
                commands = self.help_for("--work", self.work_id)
                self.assertEqual(commands & (team | shared), actions)
                self.assertIn("native", commands)
                self.assertEqual({key.partition(":")[0] for key in schemas}, commands)
                current = handle.describe()["actions"]
                self.assertNotIn("review", current)
                self.assertEqual("publish" in current, model != "delegated-work")
                self.assertEqual("delegate" in current, model != "solo")
                for name in {"review", "board", "facts"} - actions:
                    with self.assertRaisesRegex(InvalidRequest, "unknown action"):
                        handle.execute(Request(name))
                    self.step(name, expected=2)

    def test_historical_help_selects_the_original_read_commands(self):
        self.start("shared-work")
        self.handoff(self.delegate())
        evidence = self.evidence()["evidence"]
        reviewer = self.delegate(role="reviewer")
        self.step("--as", reviewer, "review", "--criterion", "merge", "--evidence-id", evidence["evidence_id"],
                  "--basis", "verified", "--verdict", "pass")
        self.handoff(reviewer)
        note = self.step("note", "--text", "from first stage")
        self.step("--revision", str(note["revision"]), "transition", "--name", "release", "--reason", "complete",
                  "--architecture", "solo", "--request-id", "change")
        current = self.help_for("--work", self.work_id)
        self.assertEqual(current, self.help_for("--work", self.work_id, entry=[*CLI, *self.project_args]))
        self.assertIn("publish", current)
        self.assertNotIn("board", current)
        historical = self.help_for("--work", self.work_id, "--stage", "s1")
        work = self.runtime.open(self.work_id, actor=self.main)
        self.assertEqual(historical, {"status", "team", "board", "receipts", "facts", "questions"})
        self.assertEqual(historical, set(work.command_schemas(stage="s1")))
        self.assertEqual(self.step("board", "--stage", "s1")["result"]["events"][0]["text"], "from first stage")
        receipts = self.step("receipts", "--stage", "s1")["result"]
        self.assertEqual(receipts[reviewer]["criteria"]["merge"]["evidence_id"], evidence["evidence_id"])
        before = (self.directory / "work.json").read_bytes()
        with self.assertRaises(InvalidRequest):
            work.execute(Request("note", {"text": "invalid"}), options=ExecutionOptions(stage="s1"))
        self.assertEqual((self.directory / "work.json").read_bytes(), before)
