import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from unittest.mock import patch

from actrell import ExecutionOptions, Runtime
from actrell.interaction.content import Guidance, ROOT
from actrell.interaction.presenter import Presenter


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


class RenderingBoundary(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        path = self.root / "actrell_architectures/open/ARCHITECTURE.md"
        path.parent.mkdir(parents=True)
        path.write_text("交付")

    def start(self, backend):
        runtime = Runtime(self.root, config={"storage": {"backend": backend, "path": backend}})
        info = runtime.architectures("open")
        item = runtime.activate("open", version=info["version"],
                                definition={"goal": "交付", "rules": ["交付"], "basis": ["交付"]})
        item.propose({"kind": "a", "objective": "example", "submission": {"note": {"type": "string"}}})
        return runtime, item

    def test_raw_replay_with_revised_explanation(self):
        root = self.root / "interaction"
        shutil.copytree(ROOT / "guidance", root / "guidance")
        file = root / "guidance/operations.md"
        file.write_text(file.read_text().replace("按每份工作的 template", "改版后按 template"))
        for backend in ("file", "sqlite"):
            runtime, item = self.start(backend)
            original = runtime.architectures("open")
            before = ExecutionOptions(request_id="ready")
            claim = ExecutionOptions(request_id="take")
            initial = item.advance(options=before)
            first = item.claim(options=claim)
            with runtime._storage.transaction(item.id) as tx:
                self.assertNotIn("template", tx.receipt("take")["result"]["works"][0])
                raw = tx.receipt("ready")["result"]
                self.assertNotIn("operations", raw)
                self.assertEqual(raw["gaps"][0]["code"], "gap.active")
            item.submit(first["works"][0]["claim"], {"note": "ok"})
            item.propose({"delivery": {"results": ["R1"], "rationale": "done"}})
            final = item.advance()
            with patch("actrell.interaction.presenter.Guidance", return_value=Guidance(root)):
                reopened = Runtime(self.root, config=runtime.config)
            info = reopened.architectures("open")
            for field in ("version", "contract_version", "definition_revision", "definition"):
                self.assertEqual(info[field], original[field])
            self.assertNotEqual(info["interaction_version"], original["interaction_version"])
            item = reopened.open(item.id)
            old = item.advance(options=before)
            self.assertFalse(old["completed"])
            self.assertEqual(old["revision"], initial["revision"])
            self.assertEqual(old["active"], initial["active"])
            replay = item.claim(options=claim)
            self.assertTrue(replay["reused"])
            self.assertEqual(replay["works"], first["works"])
            self.assertIn("改版", replay["guidance"])
            self.assertIn("replay_notice", replay)
            self.assertEqual(item.context()["revision"], final["revision"])

    def test_failure_after_successful_commit(self):
        runtime, item = self.start("file")
        item.advance()
        key = ExecutionOptions(request_id="claim")
        with patch.object(Presenter, "_view", side_effect=RuntimeError("broken view")):
            result = item.claim(options=key)
        self.assertTrue(result["accepted"])
        self.assertIn("broken view", result["interaction_error"])
        token = result["works"][0]["claim"]
        self.assertEqual(item.claim(options=key)["works"][0]["claim"], token)
        with patch("actrell.interaction.presenter.Guidance", side_effect=ValueError("missing guidance")):
            opened = Runtime(self.root, config=runtime.config).open(item.id)
            response = opened.submit(token, {"note": "ok"})
        self.assertEqual(response["interaction_error"], "missing guidance")
        self.assertEqual(item.context("R1")["detail"]["values"], {"note": "ok"})
