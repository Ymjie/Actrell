import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from actrell.interaction.content import Guidance, ROOT


class ContentTests(unittest.TestCase):
    def test_guidance_validation_and_revision(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "interaction"
            shutil.copytree(ROOT / "guidance", root / "guidance")
            before = Guidance(root)
            path = root / "guidance/operations.md"
            text = path.read_text()
            path.write_text(text.replace("领取工作", "选择工作"))
            self.assertNotEqual(before.version, Guidance(root).version)
            for bad in (text + text, "", text.replace("{{intent}}", "{{missing}}"),
                        text + "[bad](missing.md)"):
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    Guidance(root)
