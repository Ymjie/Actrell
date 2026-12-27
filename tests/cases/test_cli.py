"""Run the Skill entry point from an unrelated project, one process per call."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import IsolatedHome, write_method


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

    def test_json_protocol_and_binding(self):
        folder = self.library / "local"
        folder.mkdir(parents=True)
        (folder / "ARCHITECTURE.md").write_text("原文委托")
        config = self.root / ".actrell/config.json"
        config.parent.mkdir()
        config.write_text('{"architecture":"user/local"}')
        guide = self.call("start", "--json", "{}")
        self.assertTrue(guide["open"])
        self.assertEqual(guide["original"], "原文委托")
        self.assertIn("hint", guide)
        definition = '{"goal":"办理委托","basis":["原文委托"]}'
        missing = self.call("compile", "local", "--definition", definition, "--check", error="InvalidRequest")
        self.assertEqual((missing["field"], missing["current"]), ("version", guide["version"]))
        artifact = self.call("compile", "local", "--version", guide["version"], "--definition", definition)
        key = artifact["definition_id"]
        public = self.call("definitions", "local", "--behavior", key)
        self.assertNotIn("原文委托", json.dumps(public, ensure_ascii=False))
        report = {"reconstruction": "按要求办理", "differences": [],
                  "checks": [{"source": "原文委托", "implementation": "goal",
                              "scenario": "办理", "result": "受理委托"}]}
        self.assertTrue(self.call("definitions", "local", "--review", key, "--report", "-",
                                  stdin=json.dumps(report))["approved"])
        self.call("definitions", "local", "--select", key)
        started = self.call("start", "--json", "-", stdin='{"inputs":{"task":"校验"}}')
        key = started["instance_id"]
        config.write_text('{"architecture":"user/missing"}')
        self.assertEqual(self.call("read", "--json", json.dumps({"instance_id": key}))["inputs"]["task"], "校验")
        self.assertNotIn("architecture", self.call("read", "--json", "{} ")["instances"][0])
        request = {"instance_id": key, "view_id": started["view_id"], "action": "finish", "values": {"result": "OK"}}
        preview = self.call("act", "--json", json.dumps(dict(request, check=True)))
        self.assertTrue(preview["would_complete"])
        self.assertTrue(self.call("act", "--json", "-", stdin=json.dumps(request))["completed"])
        self.assertEqual(self.call("start", "--json", "{}", error="InvalidRequest")["code"], "architecture.missing")

    def test_caller_scoped_credential_across_cli_processes(self):
        definition = {"goal": "检查", "participation": [{"actions": ["finish"], "level": "local", "task": "审核"}]}
        write_method(self.root, "核对", definition)
        start = self.call("start", "--json", '{"name":"核对","inputs":{}}')
        key = start["instance_id"]

        def submit(op, **args):
            return self.call("act", "--json", json.dumps(dict(args, action=op, instance_id=key)))

        first = submit("@join")
        self.env["ACTRELL_CREDENTIAL"] = first["credential"]
        second = submit("@join")
        read = self.call("read", "--json", json.dumps({"instance_id": key}))
        self.assertIsNone(read["actor"])
        self.assertNotIn("@claim", read["actions"])
        missing = {"instance_id": key, "action": "@claim", "view_id": first["view_id"]}
        self.call("act", "--json", json.dumps(missing), error="InvalidRequest")
        taken = submit("@claim", view_id=first["view_id"], credential=first["credential"])
        submit("@transfer", view_id=taken["view_id"], credential=first["credential"],
               values={"to": second["actor"]["actor_id"]})
        read = self.call("read", "--json", json.dumps({"instance_id": key, "credential": second["credential"]}))
        self.assertEqual(read["actor"], second["actor"])
        taken = submit("@claim", view_id=read["view_id"], credential=second["credential"])
        done = submit("finish", values={"result": 1}, view_id=taken["view_id"], credential=second["credential"])
        self.assertEqual(done["actor"], second["actor"])
        write_method(self.root, "普通", {"goal": "普通"})
        ordinary = self.call("start", "--json", '{"name":"project/普通","inputs":{}}')
        self.assertNotIn("actor", ordinary)

    def test_transport_repairs(self):
        for argv in (("read", '{"instance_id":"ID"}', "--json"), ("finish", "--json", "{}")):
            result = subprocess.run([self.entry, *argv], cwd=self.root, env=self.env,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            error = json.loads(result.stderr)
            self.assertEqual(error["code"], "cli.arguments")
            self.assertIn("hint", error)
        self.assertEqual(self.call("instances"), [])

    def test_argument_error_is_structured(self):
        result = subprocess.run([self.entry, "read", "id", "--limit", "abc"], cwd=self.root,
                                env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["code"], "cli.arguments")
        self.assertIn("read", json.loads(result.stderr)["usage"])

    def test_json_diagnostics_and_single_stdin(self):
        for payload, code in (("", "cli.empty"), ("[]", "cli.object"), ('{"a":1,"a":2}', "cli.json_value"),
                              ('{\n"a":}', "cli.json")):
            error = self.call("act", "--json", "-", stdin=payload, error="InvalidRequest")
            self.assertEqual(error["code"], code)
            self.assertEqual(error["field"], "arguments")
        params = error
        self.assertEqual((params["line"], params["column"]), (2, 5))
        self.assertEqual(self.call("instances"), [])

    def test_special_characters_in_separate_install(self):
        self.install_fixture("research-brief")
        package = self.root / "独立 安装"
        shutil.copytree(self.entry.parent.resolve(), package, ignore=shutil.ignore_patterns("__pycache__"))
        self.entry = package / "run"
        prefix = ["--project", str(self.root / "业务 目录")]
        topic = "甲'乙\"\\丙\n$HOME 🎨"
        data = {"topic": topic, "workers": 5, "questions": [f"{i} {topic}" for i in range(300)]}
        error = self.call(*prefix, "start", "--json", "-", error="InvalidRequest",
                          stdin=json.dumps({"name": "research-brief", "inputs": data}))
        self.assertEqual(error["code"], "payload.too_large")
        self.assertEqual(error["field"], "inputs")
        self.assertEqual(self.call(*prefix, "instances"), [])
        data["questions"] = data["questions"][:90]
        created = self.call(*prefix, "start", "--json", "-",
                            stdin=json.dumps({"name": "research-brief", "inputs": data}, ensure_ascii=False))
        key = created["instance_id"]
        self.assertEqual(self.call(*prefix, "read", "--json", json.dumps({"instance_id": key, "ref": "inputs"}))["detail"], data)
