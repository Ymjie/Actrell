"""Run the Skill entry point from an unrelated project, one process per call."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import IsolatedHome
from actrell import InvalidRequest, Runtime
from .test_catalog import BASIC


class CliTests(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        skill = self.root / ".agents/skills/actrell"
        skill.parent.mkdir(parents=True)
        skill.symlink_to(Path(__file__).resolve().parents[2] / "actrell")
        self.entry = skill / "run"
        # Run CLI children on the interpreter under test, independent of the host PATH.
        self.bin = self.root / "test bin"
        self.bin.mkdir()
        self.python = self.bin / "python3"
        self.python.symlink_to(sys.executable)
        self.env = dict(os.environ, PATH=str(self.bin))

    def call(self, *args, stdin=None, error=None, launcher=()):
        proc = subprocess.run([*launcher, self.entry, *args], cwd=self.root, env=self.env, input=stdin,
                              text=True, capture_output=True)
        if error is not None:
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertEqual(proc.stdout, "")
            failure = json.loads(proc.stderr)
            self.assertEqual(failure["error"], error)
            return failure
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def take(self, key, *prefix):
        self.call(*prefix, "advance", key)
        return self.call(*prefix, "claim", key)["works"][0]["claim"]

    def test_standalone_project(self):
        package = self.root / "standalone"
        shutil.copytree(self.entry.parent.resolve(), package, ignore=shutil.ignore_patterns(
            "__pycache__", "architectures"))
        self.entry = package / "run"
        self.assertEqual(self.call("architectures")["architectures"], [])
        folder = self.library / "sample"
        folder.mkdir(parents=True)
        (folder / "ARCHITECTURE.md").write_text("# 交付")
        info = self.call("architectures", "sample")
        self.assertEqual(self.call("activate", "sample", error="InvalidRequest")["field"], "definition")
        args = ["activate", "sample", "{}", "--version", info["version"], "--definition", "-"]
        self.call(*args, "--check", stdin=json.dumps(BASIC))
        self.assertEqual(self.call("instances"), [])
        self.assertIsNone(self.call("architectures", "sample")["definition"])
        key = self.call(*args, stdin=json.dumps(BASIC))["instance_id"]
        self.call("activate", "sample")
        self.call("propose", key, json.dumps({"objective": "deliver", "kind": "finish",
                                             "submission": {"report": {"type": "string"}}}))
        token = self.take(key)
        memory = self.call("memory", key, "--content", "-", stdin="# next")
        self.assertEqual(self.call("context", key, "--memory", memory["memory_id"])["memory"]["content"], "# next")
        failure = self.call("submit", key, token, "{}", error="InvalidRequest")
        self.assertFalse(failure["accepted"])
        self.assertEqual(failure["errors"][0]["field"], "report")
        with self.assertRaises(InvalidRequest) as caught:
            Runtime(self.root).open(key).submit(token, {})
        self.assertEqual(failure, caught.exception.feedback)
        self.call("submit", key, token, '{"report":"ok"}')
        self.assertTrue(self.call("advance", key)["completed"])
        self.assertEqual(self.call("context", key, "--ref", "R1")["detail"]["values"], {"report": "ok"})
