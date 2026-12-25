"""Run the Skill entry point from an unrelated project, one process per call."""

import json
import os
import shutil
import subprocess
import sys
import unittest
import venv
from pathlib import Path
from tempfile import TemporaryDirectory

from actrell import Runtime

from . import counter


class CliTests(unittest.TestCase):
    def setUp(self):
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

    def test_package_without_builtin_definitions(self):
        source = self.entry.parent.resolve()
        package = self.root / "minimal"
        shutil.copytree(source, package, ignore=shutil.ignore_patterns(
            "__pycache__", "architectures", "atoms"))
        self.entry = package / "run"
        self.assertEqual(self.call("architectures"), [])
        self.assertEqual(self.call("atoms"), [])
        self.call("atoms", "missing", error="InvalidRequest")
        shutil.copy(counter.__file__, self.root / "counter.py")
        key = self.call("--register", "counter", "activate", "counter")["instance_id"]
        self.assertEqual(self.call("--register", "counter", "execute", key, "increment")["result"], 1)

    def test_atom_discovery_and_execution_without_builtin_architectures(self):
        source = self.entry.parent.resolve()
        package = self.root / "atom-library"
        shutil.copytree(source, package, ignore=shutil.ignore_patterns(
            "__pycache__", "architectures"))
        self.entry = package / "run"
        self.assertEqual(self.call("architectures"), [])
        self.assertTrue(self.call("atoms"))
        shutil.copy(Path(__file__).with_name("sampling.py"), self.root / "sampling.py")
        prefix = ("--register", "sampling")
        instance = self.call(*prefix, "activate", "sampling")["instance_id"]
        self.call(*prefix, "execute", instance, "sample", '{"source":"A","value":12}')
        self.call(*prefix, "execute", instance, "stop", error="InvalidState")
        self.call(*prefix, "execute", instance, "sample", '{"source":"B","value":8}')
        self.assertEqual(self.call(*prefix, "execute", instance, "stop")["result"], {"A": 12, "B": 8})
        self.assertEqual(self.call(*prefix, "describe", instance)["actions"], {})

    def test_authoring_discovery_and_project_composition(self):
        self.assertEqual([item["name"] for item in self.call("atoms")], ["collection", "revisions", "transitions"])
        info = self.call("atoms", "collection")
        self.assertEqual(info["module"], "actrell.atoms.collection")
        self.assertIn("minimum", info["methods"]["new"]["signature"])
        details = self.call("architectures", "shared-workboard", "--dev")
        self.assertEqual([item["name"] for item in details["atoms"]], ["revisions", "transitions"])
        package = self.root / "actrell_architectures"
        package.mkdir()
        shutil.copy(counter.__file__, package / "counter.py")
        (package / "pair.py").write_text(
            'from . import counter\nfrom actrell.composition import Composition, Part\n'
            'name = "pair"\nversion = "1.0"\ndescription = "Pair"\n'
            'composition = Composition(a=Part(counter, "1.0"), b=Part(counter, "1.0"))\n'
            'def initial_state(start: int = 0): return {"a": {"value": start}}\n')
        modules = ["actrell_architectures.counter", "actrell_architectures.pair"]
        self.call("--register", modules[1], "architectures", "pair")
        config = self.root / ".actrell" / "config.json"
        config.parent.mkdir(exist_ok=True)
        config.write_text(json.dumps({"architectures": {"modules": modules, "defaults": {"pair": {"start": 5}}}}))
        info = self.call("architectures", "pair", "--dev")
        self.assertEqual(info["module"], modules[1])
        self.assertEqual(info["parts"]["a"]["module"], modules[0])
        self.assertEqual(info["inputs"]["start"]["default"], 0)
        key = self.call("activate", "pair")["instance_id"]
        self.assertEqual(self.call("execute", key, "a.increment")["result"], 6)
        self.assertEqual(self.call("execute", key, "b.read")["result"], 0)

    def test_skip_unusable_python_and_preserve_stdin(self):
        self.python.rename(self.bin / f"python3.{sys.version_info.minor}")
        self.python.write_text("#!/bin/sh\nexit 1\n")
        self.python.chmod(0o755)
        link = self.bin / "actrell"
        link.symlink_to(self.entry)
        self.entry = link
        poll = self.call("activate", "quorum-vote", "-", stdin='{"choices":["上午","下午"]}')
        self.assertEqual(poll["context"]["choices"], ["上午", "下午"])
        self.assertEqual(len(Runtime(self.root).instances()), 1)

    def test_missing_python_and_uv(self):
        self.python.unlink()
        failure = self.call("instances", error="PythonUnavailable")
        self.assertIn("3.10", failure["message"])
        self.assertFalse((self.root / ".actrell").exists())

    def test_direct_python_entry_without_posix_locks(self):
        self.assertEqual(self.call("config")["storage"]["backend"], "auto")
        self.assertFalse((self.root / ".actrell").exists())
        self.entry = self.entry.with_name("__main__.py")
        script = ("import runpy,sys; sys.modules['fcntl']=None; sys.argv.pop(0); "
                  "runpy.run_path(sys.argv[0],run_name='__main__')")
        poll = self.call("activate", "quorum-vote", '{"choices":["a","b"]}', launcher=(sys.executable, "-B", "-c", script))
        self.entry = self.entry.with_name("run")
        self.assertEqual(self.call("config")["storage"]["resolved_backend"], "sqlite")
        self.assertEqual(self.call("context", poll["instance_id"]), poll)

    @unittest.skipUnless(shutil.which("uv"), "requires uv")
    def test_uv_fallback_ignores_project_dependencies(self):
        self.python.unlink()
        (self.bin / "uv").symlink_to(shutil.which("uv"))
        environment = self.root / "environment"
        venv.create(environment, symlinks=True, with_pip=False)
        self.env.update(VIRTUAL_ENV=str(environment), UV_OFFLINE="1")
        (self.root / "pyproject.toml").write_text(
            '[project]\nname = "other"\nversion = "1"\nrequires-python = "<3.10"\n'
        )
        self.assertEqual(self.call("instances"), [])
        self.call("context", "bad", error="InvalidRequest")
        self.assertFalse((self.root / "uv.lock").exists())
        self.assertFalse((self.root / ".venv").exists())

    def test_discover_activate_and_continue_poll(self):
        versions = {row["name"]: row["version"] for row in self.call("architectures")}
        self.assertEqual(versions, {
            "quorum-vote": "1.0", "goal-acceptance": "1.0", "task-submission-review": "1.0",
            "shared-workboard": "1.0", "independent-analysis": "1.0",
        })
        self.assertTrue(self.call("architectures", "quorum-vote")["inputs"]["choices"]["required"])
        poll = self.call("activate", "quorum-vote", '{"choices":["上午","下午"]}')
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

    def test_independent_analysis_resume_without_session_ids(self):
        created = self.call("activate", "independent-analysis", '{"question":"总额？"}')
        key = created["instance_id"]
        self.assertEqual(created["context"]["collaboration"]["communication"], "isolated")
        plan = self.call("execute", key, "round_plan")["result"]
        self.assertEqual([a["participant"] for a in plan["assignments"]], ["A", "B"])
        params = {"round": 1, "participant": "A", "conclusion": "12", "basis": "7+5"}
        self.call("execute", key, "submit", json.dumps(params))
        self.call("execute", key, "submit", json.dumps(params), error="ValueError")
        self.call("execute", key, "publish", '{"round":1}', error="InvalidState")
        remaining = self.call("execute", key, "round_plan")["result"]["assignments"]
        self.assertEqual([a["participant"] for a in remaining], ["B"])
        self.call("execute", key, "submit", json.dumps({**params, "participant": "B"}))
        self.assertEqual(self.call("context", key)["context"]["status"], "ready")
        self.assertEqual(self.call("execute", key, "publish", '{"round":1}')["result"]["consensus"], "12")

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
        self.call("activate", "quorum-vote", "{", error="JSONDecodeError")
        self.call("activate", "quorum-vote", "null", error="InvalidRequest")
        self.call("activate", "quorum-vote", '{"choices":["A"]}', error="ValueError")
        self.assertEqual(self.call("instances"), [])

    def test_configured_module_across_processes_and_lazy_import(self):
        path = self.root / ".actrell/config.json"
        path.parent.mkdir()
        settings = {"builtins": [], "modules": ["counter"], "defaults": {"counter": {"value": 9}}}
        path.write_text(json.dumps({"architectures": settings, "storage": {"backend": "sqlite"}}))
        shutil.copy(counter.__file__, self.root / "counter.py")
        self.assertEqual(self.call("config")["architectures"], settings)
        spec = self.call("--register", "counter", "architectures", "counter")
        self.assertEqual(spec["inputs"]["value"]["default"], 9)
        key = self.call("activate", "counter")["instance_id"]
        self.assertEqual(self.call("execute", key, "increment")["result"], 10)
        (self.root / "extra.py").write_text('raise RuntimeError("broken module")')
        settings["modules"].append("extra")
        path.write_text(json.dumps({"architectures": settings}))
        self.assertEqual(self.call("config")["architectures"], settings)
        self.assertEqual(self.call("instances")[0]["instance_id"], key)
        self.call("architectures", error="DeclarationError")
        settings["modules"] = []
        path.write_text(json.dumps({"architectures": settings}))
        self.assertEqual(self.call("architectures"), [])
        self.assertEqual(self.call("--register", "counter", "execute", key, "read")["result"], 10)

    def test_context_failure_after_creation_preserves_id(self):
        module = Path(counter.__file__).read_text()
        (self.root / "counter.py").write_text(
            module + '\ndef context(state):\n    raise ValueError("summary unavailable")\n'
        )
        prefix = ("--register", "counter")
        created = self.call(*prefix, "activate", "counter")
        self.assertEqual(created["context_error"], "summary unavailable")
        self.assertEqual(self.call(*prefix, "execute", created["instance_id"], "read")["result"], 0)
