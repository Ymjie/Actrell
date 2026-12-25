"""Run the Skill entry point from an unrelated project, one process per call."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from trellis import Runtime

from . import counter


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        skill = self.root / ".agents/skills/trellis"
        skill.parent.mkdir(parents=True)
        skill.symlink_to(Path(__file__).resolve().parents[2])
        self.entry = skill / "run"

    def call(self, *args, stdin=None, error=None):
        proc = subprocess.run([self.entry, *args], cwd=self.root, input=stdin, text=True, capture_output=True)
        if error is not None:
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertEqual(proc.stdout, "")
            failure = json.loads(proc.stderr)
            self.assertEqual(failure["error"], error)
            return failure
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_discover_activate_and_continue_vote(self):
        self.assertIn("vote", [row["name"] for row in self.call("architectures")])
        self.assertTrue(self.call("architectures", "vote")["inputs"]["choices"]["required"])
        poll = self.call("activate", "vote", '{"choices":["上午","下午"]}')
        key = poll["instance_id"]
        self.assertEqual(poll, Runtime(self.root).open(key).context())
        self.assertEqual(self.call("instances")[0]["instance_id"], key)
        self.assertNotIn("close", self.call("describe", key)["actions"])
        vote = self.call("describe", key, "cast")["examples"][0]
        self.call("execute", key, "cast", "-", stdin=json.dumps(vote))
        closed = self.call("execute", key, "close")
        self.assertEqual(closed["result"]["counts"], {"上午": 1, "下午": 0})
        self.assertTrue(self.call("context", key)["context"]["closed"])
        self.call("execute", key, "cast", json.dumps(vote), error="InvalidState")

    def test_explicit_project_module_and_retries(self):
        project = self.root / "another project"
        project.mkdir()
        shutil.copy(counter.__file__, project / "counter.py")
        prefix = ("--project", project, "--register", "counter")
        key = self.call(*prefix, "activate", "counter")["instance_id"]
        self.assertEqual(self.call("instances"), [])
        write = (*prefix, "execute", key, "increment", '{"amount":3}', "--expected-revision", "1")
        self.assertTrue(self.call(*write, "--check")["changed"])
        self.assertFalse(self.call(*write, "--request-id", "one")["reused"])
        self.assertTrue(self.call(*write, "--request-id", "one")["reused"])
        self.call(*write, error="RevisionConflict")
        self.assertEqual(self.call(*prefix, "execute", key, "read")["result"], 3)

    def test_bad_input_does_not_create_an_instance(self):
        self.call("activate", "vote", "{", error="JSONDecodeError")
        self.call("activate", "vote", "null", error="InvalidRequest")
        self.call("activate", "vote", '{"choices":["A"]}', error="ValueError")
        self.assertEqual(self.call("instances"), [])

    def test_context_failure_after_creation_preserves_id(self):
        module = Path(counter.__file__).read_text()
        (self.root / "counter.py").write_text(
            module + '\ndef context(state):\n    raise ValueError("summary unavailable")\n'
        )
        prefix = ("--register", "counter")
        created = self.call(*prefix, "activate", "counter")
        self.assertEqual(created["context_error"], "summary unavailable")
        self.assertEqual(self.call(*prefix, "execute", created["instance_id"], "read")["result"], 0)
