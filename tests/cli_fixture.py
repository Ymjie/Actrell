"""Exercise the CLI in disposable projects, with simulated session receipts."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import chdir, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1]
PYTHON = [sys.executable, "-IBS"]
CLI = [*PYTHON, str(PACKAGE)]

sys.path.insert(0, str(PACKAGE.parent))


def invoke(args, *, cwd, stdin):
    """Use the same CLI dispatcher as the Codex entry script."""
    from trellis.__main__ import run

    stdout, stderr = io.StringIO(), io.StringIO()
    with (
        chdir(cwd),
        patch.object(sys, "stdin", io.StringIO(stdin)),
        redirect_stdout(stdout),
        redirect_stderr(stderr),
    ):
        try:
            code = run(args, host_name="codex")
        except SystemExit as exc:
            code = exc.code
    return subprocess.CompletedProcess(args, code, stdout.getvalue(), stderr.getvalue())


class ProjectCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="trellis isolated ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.config = self.root / ".trellis/config.json"
        self.config.parent.mkdir()
        self.configure()
        self.project_args = ["--project", str(self.root)]
        self.entry = [*PYTHON, str(PACKAGE / "hosts/codex/scripts/entry.py"), *self.project_args]
        self.env = self.enterContext(patch.dict(os.environ, TRELLIS_PYTHON=sys.executable))
        self.members = {}
        self.a = self.root / "A.csv"
        self.b = self.root / "B.csv"
        self.a.write_text("01,A\n02,B\n03,C\n")
        self.b.write_text("02,B\n03,D\n")

    def configure(self, **extra):
        config = {"schema_version": 2, "default_architecture": "shared-work", **extra}
        self.config.write_text(json.dumps(config))

    def call(self, *args, expected=0, stdin=None, entry=None, cwd=None):
        cwd = cwd or self.root
        if entry is None:
            result = invoke([*self.project_args, *args], cwd=cwd, stdin=stdin)
        else:
            result = subprocess.run([*entry, *args], cwd=cwd, input=stdin, capture_output=True, text=True,
                                    timeout=10, check=False)
        self.assertEqual(expected, result.returncode, (args, result.stderr, result.stdout[:800]))
        if expected == 2:
            self.assertNotIn("Traceback", result.stderr)
            return result.stderr
        return json.loads(result.stdout) if result.stdout else None

    def race(self, *commands):
        def execute(command):
            return subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=10, check=False)

        with ThreadPoolExecutor(max_workers=len(commands)) as pool:
            return list(pool.map(execute, commands))

    def start(self, architecture=None, *flags):
        if architecture is not None:
            flags = ("--architecture", architecture, *flags)
        result = self.call("activate", "--outcome", "merge", *flags)
        self.work_id = result["work_id"]
        self.work = Path(result["workspace"])
        self.directory = self.root / ".trellis/work" / self.work_id
        return result

    def step(self, *args, **options):
        if args[:1] == ("--as",):
            result = self.call(*args[2:], entry=self.member_command(args[1]), **options)
        else:
            result = self.call("--work", self.work_id, *args, **options)
        if isinstance(result, dict) and "member_entry" in result:
            self.members[result["assignment"]["assignment_id"]] = result["member_entry"]
        return result

    def member_command(self, actor, *args):
        return [*self.members[actor], *args]

    def sources(self):
        for name, path in [("a", self.a), ("b", self.b)]:
            self.step("add-input", name, str(path), "--format", "csv/v1")

    def output_dir(self, actor):
        if actor is None:
            return self.work
        root = Path(self.step("--as", actor, "context", "--brief")["output_dir"])
        root.mkdir(parents=True, exist_ok=True)
        return root

    def publish(self, name="table", sources=("a@1", "b@1"), *, actor=None, file=None, expected=0):
        flags = ["--as", actor] if actor else []
        file = file or name + ".csv"
        (self.output_dir(actor) / file).write_text(f"01,{name}\n")
        refs = [v for ref in sources for v in ("--source", ref)]
        return self.step(*flags, "publish", name, file, "--format", "csv/v1", *refs, expected=expected)

    def publish_batch(self, names, *, actor=None):
        root = self.output_dir(actor)
        rows = []
        for name in names:
            (root / name).write_text(name)
            rows.append({"name": name, "path": name, "format": "text", "sources": ["a@1"]})
        flags = ["--as", actor] if actor else []
        self.step(*flags, "publish", "--batch", "-", "--request-id", "many", stdin=json.dumps(rows))

    def evidence(self, *refs):
        return self.step(
            "evidence",
            "merge",
            "--basis",
            "checked selected versions",
            *[v for ref in refs for v in ("--ref", ref)],
        )

    def delegate(self, *args, role="member", parent=None, bind=True, question="verify IDs"):
        prefix = ["--as", parent] if parent else []
        result = self.step(
            *prefix, "delegate", role, "--question", question, "--responsibility", "read back", *args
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
