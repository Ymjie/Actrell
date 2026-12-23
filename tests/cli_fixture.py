"""Exercise actual entry points in disposable projects, with simulated session receipts."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
CAPABILITIES = "offline,local-files,delegation,control,native-goal"


class ProjectCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="trellis isolated ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.config = self.root / ".trellis/config.json"
        self.config.parent.mkdir()
        self.configure()
        self.entry = [
            sys.executable,
            "-IBS",
            str(PACKAGE / "hosts/codex/scripts/entry.py"),
            "--project",
            str(self.root),
            "--available",
            CAPABILITIES,
        ]
        self.env = dict(os.environ)
        self.work = self.root / "work"
        self.gid = None
        self.members = {}
        self.a = self.root / "A.csv"
        self.b = self.root / "B.csv"
        self.a.write_text("01,A\n02,B\n03,C\n")
        self.b.write_text("02,B\n03,D\n")

    def configure(self, **extra):
        config = {"schema_version": 2, "default_architecture": "shared-work", **extra}
        self.config.write_text(json.dumps(config))

    def call(self, *args, expected=0, stdin=None, entry=None):
        result = subprocess.run(
            [*(self.entry if entry is None else entry), *args],
            check=False,
            input=stdin,
            capture_output=True,
            text=True,
            cwd=self.root,
            env=self.env,
            timeout=10,
        )
        self.assertEqual(expected, result.returncode, (args, result.stderr, result.stdout[:800]))
        if expected == 2:
            self.assertNotIn("Traceback", result.stderr)
            return result.stderr
        return json.loads(result.stdout) if result.stdout else None

    def start(self, model="shared-work", *flags):
        result = self.call("activate", "--outcome", "merge", "--architecture", model, *flags)
        self.gid = result["goal_id"]
        self.work = Path(result["workspace"])
        self.work.mkdir(parents=True, exist_ok=True)
        self.directory = self.root / ".trellis/goals" / self.gid
        return result

    def step(self, *args, **options):
        if args[:1] == ("--as",):
            result = self.call(*args[2:], entry=self.member_command(args[1]), **options)
        else:
            result = self.call("--goal", self.gid, *args, **options)
        if isinstance(result, dict) and "member_entry" in result:
            self.members[result["assignment"]["assignment_id"]] = result["member_entry"]
        return result

    def member_command(self, actor, *args):
        return [*self.members[actor], "--available", CAPABILITIES, *args]

    def sources(self):
        for name, path in [("a", self.a), ("b", self.b)]:
            self.step("add-input", name, str(path), "--format", "csv/v1")

    def publish(self, name="table", sources=("a@1", "b@1"), *, actor=None, file=None, expected=0):
        flags = ["--as", actor] if actor else []
        root = Path(self.step(*flags, "context", "--brief")["output_dir"]) if actor else self.work
        root.mkdir(parents=True, exist_ok=True)
        file = file or name + ".csv"
        (root / file).write_text("01,A,,A1\n02,B,B,A2+B1\n03,C,D,A3+B2,conflict\n")
        refs = [v for ref in sources for v in ("--source", ref)]
        return self.step(*flags, "publish", name, file, "--format", "csv/v1", *refs, expected=expected)

    def evidence(self, *refs):
        return self.step(
            "evidence",
            "merge",
            "--basis",
            "5 lines, 3 IDs, 1 conflict",
            *[v for ref in refs for v in ("--ref", ref)],
        )

    def delegate(self, *args, role="member", parent=None, bind=True):
        prefix = ["--as", parent] if parent else []
        result = self.step(
            *prefix, "delegate", role, "--question", "verify IDs", "--responsibility", "read back", *args
        )
        key = result["assignment"]["assignment_id"]
        if bind:
            self.step(*prefix, "bind", "--assignment", key, "--session-id", "session-" + key)
        return key

    def handoff(self, key, *refs, parent=None, expected=0, verdict="accepted"):
        prefix = ["--as", parent] if parent else []
        return self.step(
            *prefix,
            "handoff",
            "--assignment",
            key,
            "--session-id",
            "session-" + key,
            "--summary",
            "read back",
            "--verdict",
            verdict,
            *[v for ref in refs for v in ("--ref", ref)],
            expected=expected,
        )
