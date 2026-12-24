"""Run each self-contained API 5 scenario as the sole installed architecture."""

import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from cli_fixture import PACKAGE, ProjectCase


class Scenarios(ProjectCase):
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
