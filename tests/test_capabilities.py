"""Optional governance with the same request, storage and stage mechanics."""

import json
import shutil
from functools import partial
from unittest.mock import patch

from cli_fixture import PACKAGE, ProjectCase
from trellis.catalog import Architecture, Project
from trellis.core import Actor, PermissionDenied, Request, Runtime
from trellis.core.declarations import CatalogError
from trellis.hosts import Host


class Capabilities(ProjectCase):
    def custom(self, name, uses, actions=(), **extra):
        folder = self.root / "models" / name
        folder.mkdir(parents=True, exist_ok=True)
        spec = {"schema_version": 1, "architecture_api": 5, "title": name,
                "permissions": {"main": ["finish", "resume", "transition", *actions]}, **extra}
        if uses is not None:
            spec["uses"] = uses
        (folder / "architecture.json").write_text(json.dumps(spec))
        self.configure(architectures="models")
        return folder

    def handle(self):
        project = Project(self.root)
        runtime = Runtime(project, partial(Architecture, project=project))
        return runtime.open(self.work_id, actor=Actor(Host("codex", project).environment))

    def test_manifest_validation_and_default(self):
        self.custom("empty", None)
        self.assertEqual(self.call("discover")["architectures"]["empty"]["uses"], [])
        self.assertEqual(self.start("empty")["architecture"]["uses"], [])
        self.assertTrue(self.step("finish")["ready"])
        for uses, permission, message in (
            ("delivery", None, "list"), (["delivery"], None, "provenance"),
            (["provenance", "provenance"], None, "duplicate"), (["idempotency"], None, "unknown"),
            ([], "deliver", "delivery"), ([], "receive", "replies"), ([], "evidence", "evidence"),
            ([], "publish", "provenance"), ([], "grant-inputs", "provenance"),
            ([], "use-child-outputs", "provenance"), ([], "add-input", "provenance"),
        ):
            with self.subTest(uses=uses, permission=permission):
                self.custom("bad", uses, permissions={"member": [permission] if permission else []})
                project = Project(self.root)
                with self.assertRaisesRegex(CatalogError, message):
                    Architecture("bad", project=project)
                with self.assertRaisesRegex(CatalogError, message):
                    project.summaries()
        self.custom("bad", [], default_criterion="outcome")
        with self.assertRaisesRegex(CatalogError, "evidence"):
            Architecture("bad", project=Project(self.root))

    def test_minimal_actions_policy_gaps_and_explicit_replay(self):
        with patch("trellis.core.storage.fingerprint", side_effect=AssertionError), \
             patch("trellis.core.delivery.verify", side_effect=AssertionError):
            self.start("minimal")
            self.assertEqual(self.step("finish", "--check", expected=1)["gaps"], ["record a note first"])
            self.step("coord", "note", "--text", "approved")
            self.assertEqual(self.step("coord", "inspect")["coord"]["notes"], ["approved"])
            self.assertEqual(self.step("finish")["status"], "complete")
            snapshot = json.loads((self.directory / "work.json").read_text())
            self.assertEqual(snapshot["requests"], {})
            self.assertEqual(snapshot["stages"]["s1"]["uses"], [])
            self.assertEqual(snapshot["completion"]["acceptance_evidence"], [])
        self.start("minimal")
        command = [*self.entry, "--work", self.work_id, "coord", "note", "--text", "one", "--request-id", "once"]
        results = self.race(command, command)
        for result in results:
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(json.loads(result.stdout)["reused"] for result in results), 1)
        self.assertEqual(self.step("coord", "inspect")["coord"]["notes"], ["one"])
        self.step("coord", "note", "--text", "other", "--request-id", "once", expected=2)

    def test_disabled_actions_and_parameters_are_rejected_before_io(self):
        self.start("minimal")
        handle = self.handle()
        actions = handle.describe()["actions"]
        self.assertEqual(actions["finish"]["params"], {})
        self.assertNotIn("carry", actions["transition"]["params"])
        before = (self.directory / "work.json").read_bytes()
        for action, params, capability in (
            ("artifacts", {}, "provenance"),
            ("publish", {"name": "x", "path": "../outside", "format": "csv"}, "provenance"),
            ("add-input", {"name": "x", "path": "missing", "format": "csv"}, "provenance"),
            ("receive", {"assignment": "child", "session_id": "s", "turn_id": "t", "message": "hi"}, "replies"),
            ("evidence", {"basis": "yes"}, "evidence"),
            ("status", {"deliver": ["x@1"]}, "provenance"),
            ("finish", {"delivery": ["d"]}, "delivery"),
        ):
            with self.subTest(action=action):
                if action not in ("status", "finish"):
                    self.assertNotIn(action, actions)
                    with self.assertRaisesRegex(PermissionDenied, capability + " in uses"):
                        handle.describe(action)
                with self.assertRaisesRegex(PermissionDenied, capability + " in uses"):
                    handle.execute(Request(action, params))
        self.assertIn("delivery in uses", self.step("deliver", "--request-id", "d", "--ref", "x@1", expected=2))
        self.assertEqual((self.directory / "work.json").read_bytes(), before)

    def test_user_obligations_constrain_activation_and_transition(self):
        for flag, value, capability in (("--criterion", "ok", "evidence"), ("--expect", "x", "provenance"),
                                         ("--delivery-dir", "release", "delivery")):
            with self.subTest(flag=flag):
                error = self.call("activate", "--architecture", "minimal", "--outcome", "x", flag, value, expected=2)
                self.assertIn(capability, error)
                self.start("flow", flag, value)
                before = (self.directory / "work.json").read_bytes()
                move = ["transition", "--architecture", "minimal", "--name", "next", "--reason", "switch"]
                preview = self.step(*move, "--check", expected=1)
                result = self.step("--revision", "1", *move, "--request-id", "switch", expected=1)
                self.assertIn(capability, str(preview["gaps"]))
                self.assertEqual(preview["gaps"], result["gaps"])
                self.assertEqual((self.directory / "work.json").read_bytes(), before)
        self.start("flow")
        self.sources()
        denied = self.step(*move, "--carry", "a@1", "--check", expected=1)
        self.assertIn("provenance", str(denied["gaps"]))

    def test_auto_selection_filters_project_default_by_required_uses(self):
        self.install()
        for name in ("basic", "minimal"):
            shutil.copytree(PACKAGE / "tests/catalog" / name, self.root / "models" / name)
        self.configure(architectures="models", default_architecture="minimal")
        self.assertEqual(self.call("activate", "--outcome", "x")["architecture"]["id"], "minimal")
        for flag in ("--criterion", "--expect", "--delivery-dir"):
            chosen = self.call("activate", "--outcome", "x", flag, "y")["architecture"]
            self.assertEqual(chosen["id"], "basic")

    def test_files_and_delivery_without_evidence_still_validate_content(self):
        self.custom("files", ["provenance", "delivery"], ["publish", "deliver"])
        self.start("files", "--expect", "report", "--delivery-dir", "release")
        self.publish("report", ())
        self.assertFalse(self.step("finish", "--check", expected=1)["ready"])
        self.assertTrue(self.step("status", "--deliver", "report@1")["content_ready"])
        self.step("deliver", "--ref", "report@1", "--request-id", "release")
        path = self.root / "release/report.csv"
        original = path.read_bytes()
        path.write_text("changed")
        self.assertFalse(self.step("finish", "--delivery", "release", expected=1)["ready"])
        path.write_bytes(original)
        result = self.step("finish", "--delivery", "release")
        self.assertEqual(result["acceptance_evidence"], [])
        self.assertEqual(result["acceptance_versions"], ["report@1"])

    def test_text_evidence_is_independent_of_files(self):
        self.custom("text", ["evidence"], ["evidence"])
        self.start("text", "--criterion", "check")
        self.assertNotIn("refs", self.handle().describe("evidence")["params"])
        self.assertIn("provenance", self.step("evidence", "check", "--ref", "x@1", "--basis", "yes", expected=2))
        self.step("finish", expected=1)
        evidence = self.step("evidence", "check", "--basis", "verified")["evidence"]
        self.assertEqual(self.step("finish")["acceptance_evidence"], [evidence["evidence_id"]])
