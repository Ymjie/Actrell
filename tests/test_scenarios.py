"""Run each self-contained API 5 scenario as the sole installed architecture."""

import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from cli_fixture import PACKAGE, ProjectCase


class Scenarios(ProjectCase):
    def test_competing_solutions_choose_once_and_close_only_pending_work(self):
        self.launch("competing-solutions", "--criterion", "verify")
        self.sources()
        tasks = {name: self.delegate("--task-key", name, "--output-dir", name, "--input", ref)
                 for name, ref in (("beta", "b@1"), ("alpha", "a@1"), ("gamma", "a@1"))}
        self.step("coord", "score", "--ref", "a@1", "--points", "100", expected=2)
        for name, ref in (("beta", "b@1"), ("alpha", "a@1")):
            self.publish(name, (ref,), actor=tasks[name])
            version = name + "@1"
            self.handoff(tasks[name], version)
            self.step("coord", "score", "--ref", version, "--points", "92")
            if name == "beta":
                self.step("coord", "choose", expected=2)
        before = (self.directory / "work.json").read_bytes()
        preview = self.step("coord", "choose", "--check")
        self.assertEqual(preview["coord"]["winner"], "alpha@1")
        self.assertEqual(list(preview["close_assignments"]), [tasks["gamma"]])
        self.assertEqual(before, (self.directory / "work.json").read_bytes())
        cmd = [*self.entry, "--work", self.work_id, "coord", "choose", "--request-id"]
        results = self.race([*cmd, "first"], [*cmd, "second"])
        self.assertCountEqual([r.returncode for r in results], [0, 2])
        success = next(r for r in results if r.returncode == 0)
        self.assertEqual(json.loads(success.stdout)["revision"], preview["revision"] + 1)
        self.assertTrue(self.call(entry=success.args)["reused"])
        self.assertTrue(self.step("--as", tasks["gamma"], "context")["stop"])
        self.assertEqual(set(self.step("resume")["pending_host_cleanup"]), {tasks["gamma"]})
        self.step("evidence", "verify", "--basis", "loser", "--ref", "beta@1")
        self.step("finish", "--check", "--deliver", "alpha@1", expected=1)
        evidence = self.step("evidence", "verify", "--basis", "checked", "--ref", "alpha@1")["evidence"]
        self.b.write_text("irrelevant")
        self.step("finish", "--check", "--deliver", "alpha@1")
        original = self.a.read_bytes()
        self.a.write_text("invalid")
        self.assertIsNone(self.step("coord", "inspect")["coord"]["winner"])
        self.step("finish", "--deliver", "alpha@1", expected=1)
        self.a.write_bytes(original)
        done = self.step("finish", "--deliver", "alpha@1")
        self.assertEqual(done["acceptance_evidence"], [evidence["evidence_id"]])
        self.assertEqual(done["acceptance_receipts"], [tasks["alpha"]])
        self.step("withdraw", "--assignment", tasks["gamma"], "--session-id", "session-" + tasks["gamma"],
                  "--reason", "confirmed stopped")
        self.assertFalse(self.step("resume")["pending_host_cleanup"])

    def test_competing_solutions_wait_below_threshold_and_reconsider_stale_winner(self):
        self.launch("competing-solutions")
        self.sources()
        for key, source, score in (("one", "a@1", "87"), ("two", "b@1", "89"), ("three", "a@1", "88")):
            actor = self.delegate("--task-key", key, "--input", source, "--output-dir", key)
            self.publish(key, (source,), actor=actor)
            self.handoff(actor, key + "@1")
            self.step("coord", "score", "--ref", key + "@1", "--points", score)
            if key == "two":
                self.step("coord", "choose", expected=2)
        self.assertEqual(self.step("coord", "choose")["coord"]["winner"], "two@1")
        self.b.write_text("changed")
        self.step("coord", "score", "--ref", "three@1", "--points", "91")
        self.assertEqual(self.step("coord", "choose")["coord"]["winner"], "three@1")

    def test_debate_reveals_then_converges_after_concurrent_votes(self):
        self.launch("debate", "--criterion", "record decision")
        actors = [self.delegate() for _ in range(3)]
        first, second, _ = actors
        for number, choices in (("1", "AAB"), ("2", "BBB")):
            submit = ["coord", "submit", "--round", number, "--opinion"]
            self.step("--as", first, *submit, "independent-" + number)
            self.step("--as", first, *submit, "overwrite", expected=2)
            self.step("coord", "reveal", "--round", number, expected=2)
            for actor in (second, "main"):
                prefix = [] if actor == "main" else ["--as", actor]
                state = self.step(*prefix, "coord", "inspect")["coord"]
                self.assertFalse(state["opinions"])
                self.assertEqual(len(state["history"]), int(number) - 1)
            for actor in actors[1:]:
                self.step("--as", actor, *submit, "another view")
            self.step("coord", "reveal", "--round", number)
            visible = self.step("--as", second, "coord", "inspect")["coord"]
            self.assertEqual(visible["opinions"][first], "independent-" + number)
            commands = [self.member_command(actor, "coord", "vote", "--choice", choice, "--reason", "compared",
                                            "--round", number, "--request-id", "vote-" + number)
                        for actor, choice in zip(actors, choices)]
            for result in self.race(*commands):
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(self.call(entry=commands[0])["reused"])
            self.step("--as", first, "coord", "vote", "--round", number, "--choice", "A", "--reason", "again", expected=2)
            state = self.call("--work", self.work_id, "coord", "inspect", entry=self.entry)["coord"]
            self.assertEqual([state["votes"][a]["choice"] for a in actors], list(choices))
            if number == "1":
                self.assertIsNone(state["conclusion"])
                self.step("coord", "next", "--round", number)
                self.step("--as", first, *submit, "late", expected=2)
                self.step("resume")
        self.assertEqual(state["conclusion"], "B")
        self.step("coord", "next", "--round", "2", expected=2)
        for actor in actors:
            self.handoff(actor)
        self.step("finish", "--check", expected=1)
        self.step("evidence", "record decision", "--basis", "round two: unanimous B")
        self.assertEqual(set(self.step("finish")["acceptance_receipts"]), set(actors))

    def test_pipeline_rejoins_only_the_replaced_branch(self):
        self.launch("pipeline", "--expect", "merge")
        self.sources()
        merger = self.delegate("--task-key", "merge", "--output-dir", "merged")
        self.assertNotIn("publish", self.step("--as", merger, "context")["actions"])
        self.publish("merge", (), actor=merger, expected=2)
        left = self.delegate("--task-key", "left", "--output-dir", "left", "--input", "a@1")
        right = self.delegate("--task-key", "right", "--output-dir", "right", "--input", "b@1")
        self.publish("left", ("a@1",), actor=left)
        self.publish("right", ("b@1",), actor=right)
        self.handoff(right, "right@1")
        self.step("coord", "join", expected=2)
        self.assertFalse(self.step("--as", merger, "context")["inputs"])
        self.handoff(left, "left@1")
        first = self.step("coord", "join")["coord"]["refs"]
        self.assertEqual(first, ["left@1", "right@1"])
        self.publish("merge", first, actor=merger)
        self.a.write_text("updated")
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.assertIn("merge@1", self.step("status")["stale"])
        self.step("coord", "join", expected=2)
        new = self.delegate("--task-key", "left", "--input", "a@2", "--supersede", "left@1", "--output-dir", "redo")
        self.publish("left", ("a@2",), actor=new)
        self.handoff(new, "left@2")
        join = ["coord", "join", "--request-id", "replace"]
        preview = self.step(*join, "--check")
        self.assertEqual(preview["changes"][0]["replaced"], ["left@1"])
        self.assertIn("left@1", self.step("--as", merger, "context")["inputs"])
        updated = self.step(*join)["coord"]["refs"]
        self.assertEqual(updated, ["left@2", "right@1"])
        self.assertTrue(self.step(*join)["reused"])
        self.assertEqual(set(self.step("--as", merger, "context")["inputs"]), set(updated))
        self.publish("merge", ["right@1"], actor=merger, expected=2, file="partial.csv")
        self.publish("merge", updated, actor=merger, file="final.csv")
        self.handoff(merger, "merge@2")
        self.evidence("merge@2")
        final = self.step("finish", "--deliver", "merge@2")
        self.assertEqual(set(final["acceptance_receipts"]), {new, right, merger})
        self.assertEqual(set(final["acceptance_versions"]), {*updated, "merge@2"})

    def launch(self, name, *flags):
        package = self.install()
        self.assertFalse((package / "architectures").exists())
        catalog = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="single architecture ")))
        shutil.copytree(PACKAGE / "tests/scenarios" / name, catalog / name)
        self.configure(architectures=str(catalog), default_architecture=name)
        self.assertEqual(self.call("architectures"), [name])
        self.assertNotIn("trellis.catalog.drivers", sys.modules)
        result = self.start(name, *flags)
        self.assertEqual(result["instructions"], (catalog / name / "main.md").read_text())
        policy = sys.modules["trellis.capabilities.policy"]
        self.assertTrue(Path(policy.__file__).is_relative_to(package))
        with patch.object(policy, "kernel_view", wraps=policy.kernel_view) as views:
            self.step("context", "--brief")
            self.assertLessEqual(views.call_count, int(name != "solo"))
        return result

    def test_solo(self):
        task = self.launch("solo", "--delivery-dir", "release", "--expect", "four")
        self.assertEqual(task["acceptance"], ["merge"])
        self.sources()
        policy = sys.modules["trellis.capabilities.policy"]
        with patch.object(policy, "kernel_view", wraps=policy.kernel_view) as views:
            self.step("context", "--brief")
            self.publish_batch(["one", "two", "three", "four"])
            views.assert_not_called()
        self.evidence("four@1")
        self.step("deliver", "--ref", "four@1", "--request-id", "signed")
        self.step("finish", "--delivery", "signed")
        restored = self.call("--work", self.work_id, "resume", entry=self.entry)
        self.assertEqual(restored["completion"]["deliver"], ["four@1"])
        self.assertEqual((self.root / "release/four").read_text(), "four")
        self.assertEqual(self.start("solo", "--criterion", "checked")["acceptance"], ["checked"])
        self.step("finish", "--check", expected=1)
        self.step("evidence", "checked", "--basis", "verified")
        self.step("finish")
        self.assertNotIn("trellis.catalog.drivers", sys.modules)
