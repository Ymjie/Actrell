"""Run each self-contained API 5 scenario as the sole installed architecture."""

import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from cli_fixture import PACKAGE, ProjectCase


class Scenarios(ProjectCase):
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
        self.assertNotIn("trellis.cli.drivers", sys.modules)
        result = self.start(name, *flags)
        self.assertEqual(result["instructions"], (catalog / name / "main.md").read_text())
        policy = sys.modules["trellis.core.policy"]
        self.assertTrue(Path(policy.__file__).is_relative_to(package))
        with patch.object(policy, "kernel_view", wraps=policy.kernel_view) as views:
            self.step("context", "--brief")
            self.assertLessEqual(views.call_count, int(name != "solo"))
        return result

    def test_solo(self):
        task = self.launch("solo", "--delivery-dir", "release", "--expect", "four")
        self.assertEqual(task["acceptance"], ["merge"])
        self.sources()
        policy = sys.modules["trellis.core.policy"]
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
        self.assertNotIn("trellis.cli.drivers", sys.modules)
