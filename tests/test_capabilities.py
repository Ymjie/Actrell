"""Optional governance with the same request, storage and stage mechanics."""

import json
import shutil
from functools import partial
from unittest.mock import patch

from cli_fixture import PACKAGE, ProjectCase
from trellis.catalog import Architecture, Project
from trellis.capabilities import Actor, PermissionDenied, Request, Runtime
from trellis.kernel.declarations import DeclarationError
from trellis.kernel.policy import kernel_view
from trellis.capabilities.assembly.state import Store
from trellis.hosts import Host


class Capabilities(ProjectCase):
    def custom(self, name, uses, actions=(), **extra):
        folder = self.root / "models" / name
        folder.mkdir(parents=True, exist_ok=True)
        spec = {"schema_version": 1, "architecture_api": 6, "title": name,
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

    def test_guidance_preserves_custom_fields_and_filters_actions(self):
        folder = self.custom("advice", [], driver="driver.py")
        (folder / "driver.py").write_text('''from trellis.capabilities.contract import Driver

class Implementation(Driver):
    def guidance(self, view):
        return {"actions": ["finish", "publish"], "custom": {"topics": ["one", "two"]}, "limits": "local"}
''')
        task = self.start("advice")
        self.assertEqual(task["actions"], ["finish"])
        self.assertEqual(task["guidance"], {"custom": {"topics": ["one", "two"]}, "limits": "local"})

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
                with self.assertRaisesRegex(DeclarationError, message):
                    Architecture("bad", project=project)
                with self.assertRaisesRegex(DeclarationError, message):
                    project.summaries()
        self.custom("bad", [], default_criterion="outcome")
        with self.assertRaisesRegex(DeclarationError, "evidence"):
            Architecture("bad", project=Project(self.root))

    def test_minimal_actions_policy_gaps_and_explicit_replay(self):
        with patch("trellis.capabilities.provenance.fingerprints.fingerprint", side_effect=AssertionError), \
             patch("trellis.capabilities.delivery.files.verify", side_effect=AssertionError):
            self.start("minimal")
            self.assertEqual(self.step("finish", "--check", expected=1)["gaps"], ["record a note first"])
            self.step("coord", "note", "--text", "approved")
            self.assertEqual(self.step("coord", "inspect")["coord"]["notes"], ["approved"])
            self.assertEqual(self.step("finish")["status"], "complete")
            snapshot = json.loads((self.directory / "work.json").read_text())
            self.assertEqual(snapshot["requests"], {})
            self.assertEqual(snapshot["stages"]["s1"]["uses"], [])
            self.assertEqual(snapshot["extensions"]["evidence"]["completion"]["acceptance_evidence"], [])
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

    def test_handoff_without_archiving_original_turns(self):
        folder = self.custom("writer", ["provenance"], roles={"member": "member.md"}, permissions={
            "main": ["delegate", "bind", "handoff", "finish"], "member": ["publish"],
        })
        (folder / "member.md").write_text("Produce a report")
        self.start("writer")
        key = self.delegate("--output-dir", "part")
        self.publish("result", (), actor=key)
        handle = self.handle()
        fields = handle.describe("handoff")["params"]
        self.assertIn("ref", fields)
        self.assertTrue(fields.keys().isdisjoint({"reply_id", "turn_id", "message"}))
        for extra in ({"reply_id": "old"}, {"message": "hi", "turn_id": "step"}):
            with self.assertRaisesRegex(PermissionDenied, "replies in uses"):
                handle.execute(Request("handoff", {"assignment": key, "session_id": "session-" + key, **extra}))
        self.assertEqual(self.step("team", "--detail")["replies"], {})
        self.handoff(key, "result@1")
        self.assertEqual(self.step("finish", "--deliver", "result@1")["status"], "complete")

    def test_text_only_delegation_and_archived_turn(self):
        folder = self.custom("talk", ["replies"], ["delegate", "bind", "handoff", "receive"],
                             roles={"member": "member.md"})
        (folder / "member.md").write_text("Reply directly")
        self.start("talk")
        params = self.handle().describe("delegate")["params"]
        self.assertTrue(params.keys().isdisjoint({"input", "outputs", "output_dir", "supersede"}))
        command = ["delegate", "member", "--question", "Check?", "--responsibility", "review"]
        for option in ("--output-dir", "--input", "--supersede"):
            self.assertIn("provenance", self.step(*command, option, "x", expected=2))
        actor = self.delegate()
        sender = ["--assignment", actor, "--session-id", "session-" + actor]
        raw = self.step("receive", *sender, "--message", "checked", "--turn-id", "1")["reply"]
        self.step("handoff", *sender, "--reply-id", raw["reply_id"], "--verdict", "accepted")
        self.assertTrue(self.step("finish")["ready"])

    def test_disabled_views_skip_old_files_while_history_and_late_turns_remain_available(self):
        self.start()
        self.sources()
        actor = self.delegate("--input", "a@1", "--output-dir", "part")
        self.publish("table", ("a@1",), actor=actor)
        sender = ["--assignment", actor, "--session-id", "session-" + actor]
        self.step("handoff", *sender, "--message", "done", "--ref", "table@1", "--verdict", "accepted")
        registered = self.evidence("table@1")
        move = ["--revision", str(registered["revision"]), "transition", "--name", "notes", "--reason", "done",
                "--architecture", "minimal", "--request-id", "next"]
        self.step(*move)
        self.assertTrue(self.step(*move)["reused"])
        project = Project(self.root)
        store = Store(Host("codex", project).environment, self.work_id, partial(Architecture, project=project))
        with patch("trellis.capabilities.provenance.fingerprints.fingerprint", side_effect=AssertionError):
            view = kernel_view(store.load())
            self.assertFalse(view.query("provenance", "current", ["table@1"]))
            self.assertFalse(view.query("provenance", "accepted", "table@1"))
            self.assertFalse(view.query("evidence", "accepted_refs", actor))
            self.assertFalse(view.query("evidence", "accepted_receipt", actor))
            self.assertFalse(view.query("evidence", "valid_evidence", registered["evidence"]["evidence_id"]))
            self.assertIn("provenance", view.query("provenance", "version_issue", "table@1"))
            self.assertFalse(self.step("context")["current"])
            self.assertEqual(self.step("coord", "inspect")["coord"], {
                "uses": [], "notes": [], "versions": [], "replies": [], "evidence": [], "deliveries": [],
            })
            self.step("coord", "note", "--text", "done")
            self.step("finish")
            notice = ["receive", *sender, "--turn-id", "late", "--message", "extra"]
            self.assertTrue(self.step(*notice)["reply"]["late"])
            self.assertTrue(self.step(*notice)["reused"])
            resumed = self.step("resume")
            self.assertEqual(resumed["assignment_progress"][actor]["published_refs"], ["table@1"])
            self.assertEqual(resumed["assignment_progress"][actor]["progress"], "unverified")
        self.assertEqual(len(self.step("status", "--stage", "s1", "--detail")["replies"]), 2)
        self.assertEqual(self.step("team", "--stage", "s1")["team"][0]["accepted_refs"], ["table@1"])

    def test_capability_snapshot_survives_declaration_changes_and_protects_older_files(self):
        self.custom("files", ["provenance"], ["publish"])
        self.start("files")
        self.custom("files", ["provenance", "evidence"], ["publish", "evidence"])
        self.assertEqual(self.handle().describe()["uses"], ["provenance"])
        self.assertNotIn("evidence", self.step("context")["actions"])
        self.publish("table", ())
        self.assertTrue(self.step("finish", "--deliver", "table@1", "--check")["ready"])
        path = self.directory / "work.json"
        legacy = json.loads(path.read_text())
        del legacy["stages"]["s1"]["uses"]
        path.write_text(json.dumps(legacy))
        before = path.read_bytes()
        self.assertIn("incompatible stage format", self.step("finish", expected=2))
        self.assertEqual(path.read_bytes(), before)

    def test_transition_to_minimal_still_rechecks_the_old_stage_inputs(self):
        self.start()
        self.sources()
        current = self.evidence("a@1")
        old = (self.directory / "work.json").read_bytes()
        commit = Store.commit

        def replace_before_lock(store, work, **kwargs):
            self.assertFalse(work.uses)
            self.a.write_text("changed before commit")
            commit(store, work, **kwargs)

        with patch.object(Store, "commit", replace_before_lock):
            error = self.step("--revision", str(current["revision"]), "transition", "--name", "notes",
                              "--reason", "done", "--architecture", "minimal", "--request-id", "switch", expected=2)
        self.assertIn("file changed before commit", error)
        self.assertEqual((self.directory / "work.json").read_bytes(), old)
