"""Work, stage and identity independently scope command discovery."""

import subprocess

from cli_fixture import CORE, ProjectCase

from trellis import Actor, ExecutionOptions, InvalidRequest, Project, Request, Runtime
from trellis.hosts import Host


class SchemaCommands(ProjectCase):
    def help_for(self, *args):
        result = subprocess.run([*self.entry, *args, "--help"], text=True, capture_output=True, check=True)
        return {line.split()[0] for line in result.stdout.splitlines() if line.startswith("    ") and line[4:5].isalpha()}

    def test_cli_and_python_commands_are_owned_by_each_architecture(self):
        self.assertEqual(self.help_for(), {"hosts", "architectures", "discover", "activate"})
        project = Project(self.root)
        main = Actor(Host("codex", project).environment)
        for model, actions in [("solo", set()), ("delegated-work", {"review"}),
                               ("shared-work", {"review", "board", "facts"})]:
            with self.subTest(model=model):
                self.start(model)
                handle = Runtime(project).open(self.work_id, actor=main)
                commands = self.help_for("--work", self.work_id)
                self.assertEqual(commands & {"review", "board", "facts"}, actions)
                self.assertNotIn("coord", commands)
                self.assertNotIn("host:launch", commands)
                self.assertIn("native", commands)
                self.assertEqual({key.split(":")[0] for key in handle.command_schemas()}, commands)
                current = handle.describe()["actions"]
                self.assertNotIn("review", current)
                for name in {"review", "board", "facts"} - actions:
                    self.assertNotIn(name, current)
                    with self.assertRaises(InvalidRequest):
                        handle.execute(Request(name))
                    self.step(name, expected=2)

    def test_historical_help_selects_the_original_read_commands(self):
        self.start("shared-work")
        evidence = self.evidence()["evidence"]
        reviewer = self.delegate(role="reviewer")
        self.step("--as", reviewer, "review", "--criterion", "merge", "--evidence-id", evidence["evidence_id"],
                  "--basis", "verified", "--verdict", "pass")
        self.handoff(reviewer)
        note = self.step("note", "--text", "from first stage")
        self.step("--revision", str(note["revision"]), "transition", "--name", "release", "--reason", "complete",
                  "--architecture", "solo", "--request-id", "change")
        self.assertNotIn("board", self.help_for("--work", self.work_id))
        help_text = subprocess.run([*CORE, "--project", str(self.root), "--work", self.work_id, "--help"],
                                   check=True, text=True, capture_output=True).stdout
        self.assertIn("publish", help_text)
        self.assertNotIn("board", help_text)
        historical = self.help_for("--work", self.work_id, "--stage", "s1")
        self.assertIn("board", historical)
        self.assertIn("receipts", historical)
        self.assertNotIn("note", historical)
        self.assertEqual(self.step("board", "--stage", "s1")["result"]["events"][0]["text"], "from first stage")
        receipts = self.step("receipts", "--stage", "s1")["result"]
        self.assertEqual(receipts[reviewer]["criteria"]["merge"]["evidence_id"], evidence["evidence_id"])
        project = Project(self.root)
        work = Runtime(project).open(self.work_id, actor=Actor(Host("codex", project).environment))
        before = (self.directory / "work.json").read_bytes()
        with self.assertRaises(InvalidRequest):
            work.execute(Request("note", {"text": "invalid"}), options=ExecutionOptions(stage="s1"))
        self.assertEqual((self.directory / "work.json").read_bytes(), before)
