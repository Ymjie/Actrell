"""Work, stage and identity independently scope command discovery."""

import shlex
import subprocess
from dataclasses import replace
from unittest.mock import patch

from cli_fixture import CLI, ProjectCase

from trellis import Actor, ExecutionOptions, InvalidRequest, Project, Request, Runtime
from trellis.architectures import delegated_work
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

    def test_parameter_change_drives_usage_validation_and_python_description(self):
        commands = delegated_work.commands
        delegate = commands["delegate"]
        question = replace(delegate.fields["question"], item_name="task", choices=("count", "compare"))
        updated = replace(delegate, fields={**delegate.fields, "question": question})
        with patch.dict(commands, delegate=updated):
            created = self.start("delegated-work")
            work = self.runtime.open(self.work_id, actor=self.main)
            self.assertEqual(work.describe("delegate")["params"]["question"]["choices"], ["count", "compare"])
            raw = work.execute(Request("context"))["guidance"]["next"]
            self.assertEqual(raw["params"], {"role": "member"})
            self.assertNotIn("usage", raw)
            step = created["guidance"]["next"]
            self.assertEqual(step, self.step("context", "--brief")["guidance"]["next"])
            args = shlex.split(step["usage"])
            self.assertEqual(args[args.index("--task") + 1], "<count|compare>")
            args[args.index("<responsibility>")] = "read back"
            args[args.index("<count|compare>")] = "count"
            result = self.step(*args)
            self.assertEqual(result["assignment"]["question"], "count")
            self.assertNotIn("usage", self.step("context")["guidance"]["next"])
            with self.assertRaises(InvalidRequest):
                work.execute(Request("delegate", dict(raw["params"], responsibility="verify", question="other")))

    def test_targeted_guidance_uses_current_reply_and_field_constraints(self):
        self.start("shared-work")
        self.delegate()
        actor = self.delegate()
        sender = ["--assignment", actor, "--session-id", "session-" + actor]
        reply = self.step("receive", *sender, "--turn-id", "one", "--message", "ok")["reply"]
        step = self.step("context")["guidance"]["next"]
        self.assertEqual(step, self.step("context", "--brief")["guidance"]["next"])
        args = shlex.split(step["usage"])
        self.assertEqual(args[1:5], sender)
        self.assertNotIn("--summary", args)
        args[args.index("<reply_id>")] = reply["reply_id"]
        args[args.index("<accepted|partial|blocked>")] = "accepted"
        self.step(*args, "--message", "other", expected=2)
        self.assertEqual(self.step(*args)["reply"]["reply_id"], reply["reply_id"])

    def test_review_constraints_reach_help_and_both_entry_points(self):
        self.start("delegated-work")
        reviewer = self.delegate(role="reviewer")
        actor = Actor(assignment_id=reviewer, member_key=self.members[reviewer][-1].split("=", 1)[1])
        work = self.runtime.open(self.work_id, actor=actor)
        spec = work.describe("review")
        self.assertEqual(spec["require_any"], ["ref", "criterion"])
        self.assertEqual(spec["params"]["criterion"]["requires"], ["evidence_id"])
        help_text = subprocess.check_output([*self.member_command(reviewer), "review", "--help"], text=True)
        self.assertIn("requires --evidence-id", " ".join(help_text.split()))
        for params in ({}, {"criterion": "merge"}, {"criterion": "merge", "ref": ["x@1"], "evidence_id": "ev"}):
            with self.assertRaises(InvalidRequest):
                work.execute(Request("review", dict(params, basis="checked", verdict="pass")))
        self.step("--as", reviewer, "review", "--criterion", "merge", "--basis", "ok", "--verdict", "pass", expected=2)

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
