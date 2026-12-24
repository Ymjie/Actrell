"""Exercise the CLI in disposable projects, with simulated session receipts."""

import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import chdir, redirect_stderr, redirect_stdout
from functools import cache
from pathlib import Path
from unittest.mock import patch

PACKAGE = Path(__file__).resolve().parents[1]
PYTHON = [sys.executable, "-IBS"]
CORE = [*PYTHON, str(PACKAGE)]

with patch.object(sys, "path", [str(PACKAGE.parent), *sys.path]):
    from trellis import cli


def invoke(command, *, cwd, stdin):
    """Run the Python entry point with fresh process arguments and streams."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with (
        chdir(cwd),
        patch.object(sys, "path", sys.path.copy()),
        patch.object(sys, "argv", command[len(PYTHON):]),
        patch.object(sys, "stdin", io.StringIO(stdin)),
        redirect_stdout(stdout),
        redirect_stderr(stderr),
    ):
        try:
            runpy.run_path(sys.argv[0], run_name="__main__")
            code = 0
        except SystemExit as exc:
            code = exc.code
    return subprocess.CompletedProcess(command, code, stdout.getvalue(), stderr.getvalue())


class ProjectCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="trellis isolated ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.config = self.root / ".trellis/config.json"
        self.config.parent.mkdir()
        self.configure()
        self.entry = [*PYTHON, str(PACKAGE / "hosts/codex/scripts/entry.py"), "--project", str(self.root)]
        self.env = self.enterContext(patch.dict(os.environ, TRELLIS_PYTHON=sys.executable))
        # Architecture drivers install a finder and import project-local modules.
        self.enterContext(patch.object(sys, "meta_path", sys.meta_path.copy()))
        self.enterContext(patch.dict(sys.modules))
        self.enterContext(patch.dict(sys.path_importer_cache))
        # Reuse the command grammar within one test. Each call still parses its own argv.
        self.enterContext(patch.object(cli, "parser", cache(cli.parser)))
        self.members = {}
        self.a = self.root / "A.csv"
        self.b = self.root / "B.csv"
        self.a.write_text("01,A\n02,B\n03,C\n")
        self.b.write_text("02,B\n03,D\n")

    def install(self, *, host="codex"):
        package = self.root / "trellis"
        (package / "hosts").mkdir(parents=True)
        for name in ("__init__.py", "__main__.py", "hosts/__init__.py", "hosts/member_entry.py"):
            shutil.copyfile(PACKAGE / name, package / name)
        for folder in ("kernel", "capabilities", "catalog", "cli"):
            shutil.copytree(PACKAGE / folder, package / folder, ignore=shutil.ignore_patterns("__pycache__"))

        # Import the copy once per project. Member commands still run in fresh
        # interpreters so a previously imported host cannot mask a missing one.
        for name in list(sys.modules):
            if name.partition(".")[0] == "trellis":
                del sys.modules[name]

        if host == "codex":
            shutil.copytree(PACKAGE / "hosts/codex", package / "hosts/codex")
            self.entry = [*PYTHON, str(package / "hosts/codex/scripts/entry.py"), "--project", str(self.root)]
        else:
            self.entry = [*PYTHON, str(package), "--project", str(self.root), "--host", host]
        return package

    def configure(self, **extra):
        config = {"schema_version": 2, "default_architecture": "flow",
                  "architectures": str(PACKAGE / "tests/catalog"), **extra}
        self.config.write_text(json.dumps(config))

    def call(self, *args, expected=0, stdin=None, entry=None, cwd=None):
        command = [*(self.entry if entry is None else entry), *args]
        cwd = cwd or self.root
        # External scripts and standalone members need a clean interpreter.
        if entry is None or entry == CORE:
            result = invoke(command, cwd=cwd, stdin=stdin)
        else:
            result = subprocess.run(command, cwd=cwd, input=stdin, capture_output=True, text=True, timeout=10)
        self.assertEqual(expected, result.returncode, (args, result.stderr, result.stdout[:800]))
        if expected == 2:
            self.assertNotIn("Traceback", result.stderr)
            return result.stderr
        return json.loads(result.stdout) if result.stdout else None

    def race(self, *commands):
        def execute(command):
            return subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=10)

        with ThreadPoolExecutor(max_workers=len(commands)) as pool:
            return list(pool.map(execute, commands))

    def start(self, model="flow", *flags):
        result = self.call("activate", "--outcome", "merge", "--architecture", model, *flags)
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
        (self.output_dir(actor) / file).write_text("01,A,,A1\n02,B,B,A2+B1\n03,C,D,A3+B2,conflict\n")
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
            "5 lines, 3 IDs, 1 conflict",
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
