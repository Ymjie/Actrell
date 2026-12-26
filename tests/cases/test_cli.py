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

    def test_argument_error_is_structured(self):
        result = subprocess.run([self.entry, "context", "id", "--limit", "abc"], cwd=self.root,
                                env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["code"], "cli.arguments")
        self.assertIn("context", json.loads(result.stderr)["usage"])

    def test_json_diagnostics_and_single_stdin(self):
        for payload, code in (("", "cli.empty"), ("[]", "cli.object"), ('{"a":1,"a":2}', "cli.json_value"),
                              ('{\n"a":}', "cli.json")):
            error = self.call("propose", "ID", "-", stdin=payload, error="InvalidRequest")
            self.assertEqual(error["code"], code)
            self.assertIn("propose ID", error["usage"])
            self.assertEqual(error["field"], "proposal")
        params = error["violation"]["parameters"]
        self.assertEqual((params["line"], params["column"]), (2, 5))
        error = self.call("activate", "sample", "-", "--definition", "-", stdin="{}", error="InvalidRequest")
        self.assertEqual(error["code"], "cli.stdin")
        self.assertEqual(self.call("instances"), [])

    def test_special_characters_in_separate_install(self):
        package = self.root / "独立 安装"
        shutil.copytree(self.entry.parent.resolve(), package, ignore=shutil.ignore_patterns("__pycache__"))
        self.entry = package / "run"
        prefix = ["--project", str(self.root / "业务 目录")]
        topic = "甲'乙\"\\丙\n$HOME 🎨"
        data = {"topic": topic, "workers": 5, "questions": [f"{i} {topic}" for i in range(300)]}
        error = self.call(*prefix, "activate", "research-brief", "-", stdin=json.dumps(data), error="InvalidRequest")
        self.assertEqual(error["code"], "payload.too_large")
        self.assertEqual(error["field"], "inputs")
        self.assertEqual(self.call(*prefix, "instances"), [])
        data["questions"] = data["questions"][:90]
        created = self.call(*prefix, "activate", "research-brief", "-", stdin=json.dumps(data, ensure_ascii=False))
        key = created["instance_id"]
        self.assertEqual(self.call(*prefix, "context", key, "--ref", "inputs")["detail"], data)
        memory = self.call(*prefix, "memory", key, "--content", "-", stdin=topic)
        self.assertEqual(self.call(*prefix, "memory", key, memory["memory_id"])["content"], topic)

    def test_public_cli_examples(self):
        import re
        import shlex

        for command in ("activate", "propose", "submit", "claim", "context"):
            help_text = subprocess.check_output([self.entry, command, "--help"], env=self.env, text=True)
            self.assertIn(command + " ", help_text)
            self.assertIn("research-brief" if command == "activate" else "ID", help_text)
        page = (self.entry.parent / "references/cli.md").read_text()
        commands = re.findall(r'^"\$RUN" (.+)$', page, re.M)
        inputs = re.search(r"<<'JSON'\n(.*?)\nJSON", page, re.S).group(1)
        names = {}
        for command in commands:
            args = shlex.split(command.split(' <<')[0])
            result = self.call(*(names.get(arg, arg) for arg in args), stdin=inputs if '-' in args else None)
            if args[0] == 'activate':
                names['ID'] = result['instance_id']
            if args[0] == 'claim':
                names['CLAIM'] = result['works'][0]['claim']
        self.assertEqual(self.call('context', names['ID'], '--ref', 'R1')['detail']['values']['answer'], '3')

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
        self.assertIsNone(self.call("architectures", "sample")["definition_id"])
        key = self.call(*args, stdin=json.dumps(BASIC))["instance_id"]
        self.call("activate", "sample")
        self.call("propose", key, json.dumps({"objective": "deliver", "kind": "finish",
                                             "submission": {"report": {"type": "string"}}}))
        token = self.take(key)
        memory = self.call("memory", key, "--content", "-", stdin="# next")
        self.assertEqual(self.call("context", key, "--memory", memory["memory_id"])["memory"]["content"], "# next")
        failure = self.call("submit", key, token, "{}", error="InvalidRequest")
        self.assertFalse(failure["accepted"])
        self.assertEqual(failure["field"], "report")
        with self.assertRaises(InvalidRequest) as caught:
            Runtime(self.root).open(key).submit(token, {})
        self.assertEqual(failure, caught.exception.feedback)
        self.call("submit", key, token, '{"report":"ok"}')
        self.assertTrue(self.call("advance", key)["completed"])
        self.assertEqual(self.call("context", key, "--ref", "R1")["detail"]["values"], {"report": "ok"})

    def test_precompile_select_trial_and_export(self):
        arch = self.library / "sample"
        arch.mkdir(parents=True)
        (arch / "ARCHITECTURE.md").write_text("交付")
        (arch / "constraints.py").write_text("def validate_definition(ctx): pass")
        info = self.call("compile", "sample")
        self.assertIn("contract", info)
        self.assertIn("trust user/sample", info["authorization"])
        args = ["compile", "sample", "--version", info["version"], "--definition", "-"]
        denied = self.call(*args, stdin=json.dumps(BASIC), error="InvalidRequest")
        self.assertIn("trust user/sample", denied["hint"])
        self.call("trust", "user/sample", "--version", info["version"])
        self.call(*args, "--check", stdin=json.dumps(BASIC))
        self.assertFalse(self.call("definitions", "sample")["candidates"])
        first = self.call(*args, "--model", "A", stdin=json.dumps(BASIC))["definition_id"]
        second = self.call(*args, stdin=json.dumps({**BASIC, "dynamic_roles": True}))["definition_id"]
        diff = self.call("definitions", "sample", "--diff", first, second)
        self.assertEqual(diff, Runtime(self.root).definitions("sample", diff=(first, second)))
        self.assertEqual(self.call("definitions", "sample", "--ref", first)["provenance"]["model"], "A")
        self.call("definitions", "sample", "--select", first, "--expected-revision", "0")
        self.assertEqual(self.call("architectures", "sample")["definition_id"], first)
        trial = self.call("activate", "sample", "--trial", "--definition-id", second, "{}")
        key = trial["trial_id"]
        self.assertEqual(self.call("context", key)["definition_id"], second)
        self.assertEqual(self.call("trials")[0]["trial_id"], key)
        self.assertFalse(self.call("instances"))
        self.call("trials", "--remove", key)
        self.call("definitions", "sample", "--export", second, "--output", str(arch))
        self.assertEqual(self.call("activate", "sample")["definition_id"], first)
        self.call("trust", "user/sample", "--version", info["version"], "--revoke")
        self.assertEqual(self.call("trust")["trusted"], {})
