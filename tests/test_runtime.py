"""Pure Python lifecycle with injected project, loader and host environment."""

import io
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Event
from unittest.mock import patch
from pathlib import Path

from cli_fixture import PACKAGE, PYTHON, ProjectCase
from trellis.catalog import Architecture, Project
from trellis.capabilities import Actor, ExecutionOptions, InvalidRequest, PermissionDenied, Request, Runtime
from trellis.capabilities import InvalidState, RequestConflict, RevisionConflict
from trellis.capabilities.architectures import Decision, Driver
from trellis.hosts import Host


class RuntimeTests(ProjectCase):
    def test_python_runtime_can_run_without_cli_or_host_packages(self):
        package = self.root / "trellis"
        package.mkdir()
        shutil.copyfile(PACKAGE / "__init__.py", package / "__init__.py")
        for folder in ("kernel", "capabilities", "catalog"):
            shutil.copytree(PACKAGE / folder, package / folder)
        session = """from functools import partial
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd()))
from trellis.catalog import Architecture, Project
from trellis.capabilities import Actor, Request, Runtime

class Local:
    name = 'local'
    project = Project(Path.cwd())
    supported = allowed = {'offline'}
    recovery_actions = ()
    def identity(self):
        return {}
    def require(self, *features):
        if missing := set(features) - self.allowed:
            raise ValueError(f'unavailable features: {missing}')

host = Local()
actor = Actor(host)
runtime = Runtime(host.project, partial(Architecture, project=host.project))
created = runtime.activate(Request('activate', {'outcome': 'check'}), actor=actor)
work = runtime.open(created['work_id'], actor=actor)
assert 'publish' in work.describe()['blocked']
work.execute(Request('coord:note', {'text': 'checked'}))
assert work.execute(Request('coord:inspect'))['coord']['notes'] == ['checked']
assert not {'trellis.capabilities.delivery.transactions', 'trellis.capabilities.evidence.registration', 'trellis.capabilities.delegation.replies'} & sys.modules.keys()
work.execute(Request('evidence', {'criterion': 'check', 'basis': 'checked'}))
assert work.execute(Request('finish'))['status'] == 'complete'
assert 'trellis.capabilities.evidence.registration' in sys.modules
assert not {'trellis.capabilities.delivery.transactions', 'trellis.capabilities.delegation.replies'} & sys.modules.keys()
assert 'trellis.cli' not in sys.modules and 'trellis.hosts' not in sys.modules
"""
        result = subprocess.run([*PYTHON, "-c", session], cwd=self.root, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def setUp(self):
        super().setUp()
        project = Project(self.root)
        self.main = Actor(Host("codex", project).environment)
        self.runtime = Runtime(project, partial(Architecture, project=project))
        self.created = self.runtime.activate(Request("activate", {"outcome": "find duplicates"}), actor=self.main)
        self.work_id = self.created["work_id"]
        self.handle = self.runtime.open(self.work_id, actor=self.main)
        self.request = Request("delegate", {
            "role": "member", "responsibility": "check IDs", "question": "which IDs repeat?",
            "output_dir": "out", "outputs": [{"name": "duplicates", "path": "ids.csv", "format": "csv"}],
        })

    def test_python_only_handoff_and_completion(self):
        handle = self.handle
        initial = handle.describe()
        spec = handle.describe("delegate")
        self.assertEqual(spec["instance_id"], initial["instance_id"])
        self.assertEqual(spec["params"]["input"]["default"], [])
        outputs = spec["params"]["outputs"]
        self.assertEqual(outputs["requires"], ["output_dir"])
        self.assertEqual(set(outputs["properties"]), {"name", "path", "format"})
        self.assertTrue(all(field["required"] for field in outputs["properties"].values()))
        self.assertEqual(spec["missing"], ["role", "responsibility", "question"])
        self.assertEqual(initial["actions"]["coord:vote"]["missing"], ["choice"])
        self.assertNotIn("grant-inputs", initial["actions"])
        self.assertNotIn("bind", initial["actions"])
        preview = handle.execute(self.request, options=ExecutionOptions(check=True))
        self.assertEqual(preview["revision"], initial["revision"])
        self.assertNotIn("member_key", preview)
        options = ExecutionOptions(request_id="orders-1", expected_revision=preview["revision"])
        first = handle.execute(self.request, options=options)
        replay = self.runtime.open(self.work_id, actor=self.main).execute(self.request, options=options)
        self.assertTrue(replay["reused"])
        self.assertEqual(first["member_key"], replay["member_key"])
        self.assertNotIn(first["member_key"], (self.root / ".trellis/work" / self.work_id / "work.json").read_text())
        key = first["assignment"]["assignment_id"]
        self.assertEqual(handle.describe("bind")["targets"], [key])
        member = self.runtime.open(self.work_id, actor=Actor(assignment_id=key, member_key=first["member_key"]))
        self.assertEqual(member.execute(Request("context"))["pending"], "bind")
        self.assertEqual(list(member.describe()["actions"]), ["context"])
        sender = {"assignment": key, "session_id": "worker-1"}
        handle.execute(Request("bind", sender))
        with self.assertRaises(PermissionDenied):
            member.describe("finish")
        task = member.execute(Request("context"))
        publication = member.describe("publish")["publication"]
        row, = publication["rows"]
        output = Path(task["output_dir"]) / row["path"]
        output.parent.mkdir()
        output.write_text("41\n")
        ref = member.execute(Request("publish", row))["artifact"]["ref"]
        delta = member.execute(Request("context", {"since": task}))
        self.assertIn(ref, delta["changes"]["produced"])
        self.assertIn("publication", delta["removed"])
        reply = handle.execute(Request("receive", dict(sender, turn_id="1", message="  41\n")))["reply"]
        self.assertEqual(reply["message"], "  41\n")
        self.assertEqual(reply["source"], "caller_reported")
        handle.execute(Request("handoff", dict(sender, reply_id=reply["reply_id"], verdict="accepted", ref=[ref])))
        self.assertTrue(member.execute(Request("context"))["stop"])
        self.assertTrue(member.describe()["stop"])
        final = Request("finish", {"deliver": [ref]})
        self.assertFalse(handle.execute(final)["ready"])
        handle.execute(Request("evidence", {"criterion": "find duplicates", "basis": "checked 41", "refs": [ref]}))
        self.assertEqual(handle.execute(final)["status"], "complete")

    def test_descriptions_follow_each_target_and_current_source_choices(self):
        self.sources()
        writer = self.delegate("--input", "a@1", "--output-dir", "writer")
        other = self.delegate(bind=False)
        main = self.handle
        withdraw = main.describe("withdraw")
        self.assertEqual(withdraw["missing_by_target"], {writer: ["session_id"], other: []})
        main.execute(Request("bind", {"assignment": other, "session_id": "second"}))
        self.assertIn("session_id", main.describe("withdraw")["missing"])
        self.assertIn("summary", main.describe("handoff")["missing"])
        main.execute(Request("receive", {"assignment": other, "session_id": "second", "turn_id": "1", "message": "ok"}))
        task = self.step("context")
        expected = {writer: ["summary"], other: ["reply_id"]}
        self.assertEqual(task["missing_by_target"]["handoff"], expected)
        self.assertEqual(main.describe("handoff")["missing_by_target"], expected)
        member = Actor(assignment_id=writer, member_key=self.members[writer][-1].split("=", 1)[1])
        worker = self.runtime.open(self.work_id, actor=member)
        self.assertNotIn("sources", worker.describe("publish")["missing"])
        main.execute(Request("coord:grant", {"assignment": writer, "input": ["b@1"]}))
        publish = worker.describe("publish")
        self.assertNotIn("publication", publish)
        self.assertIn("sources", publish["missing"])
        self.assertEqual(publish["source_choices"], ["a@1", "b@1"])
        self.assertEqual(publish["source_choices"], self.step("--as", writer, "context")["source_choices"])

    def test_capabilities_and_bad_options(self):
        limited = self.runtime.open(self.work_id, actor=Actor(self.main.host, remaining_slots=0))
        self.assertIn("delegate", limited.describe()["blocked"])
        with self.assertRaises(PermissionDenied):
            limited.describe("delegate")
        for options in ({"check": 1}, {"expected_revision": True}, {"stage": ""}, {"request_id": []}, {"instance_id": " "}):
            with self.assertRaises(InvalidRequest):
                ExecutionOptions(**options)
        with self.assertRaises(InvalidRequest):
            limited.execute(Request("context"), options=ExecutionOptions(instance_id="other"))
        with self.assertRaises(PermissionDenied):
            Actor(self.main.host, assignment_id="x", member_key="y")
        with self.assertRaises(InvalidRequest):
            self.runtime.activate(Request("activate", {"outcome": "x", "host": "fake"}), actor=self.main)

    def test_history_and_transition_replay(self):
        options = ExecutionOptions(request_id="switch", expected_revision=self.created["revision"])
        request = Request("transition", {"architecture": "basic", "name": "next", "reason": "done"})
        self.assertTrue(self.handle.execute(request, options=options)["ready"])
        replay = self.handle.execute(request, options=options)
        self.assertEqual(replay["committed_stage"], "s1")
        self.assertNotIn("coord:inspect", self.handle.describe()["actions"])
        past = self.handle.execute(Request("coord:inspect"), options=ExecutionOptions(stage="s1"))
        self.assertEqual(past["coord"]["phase"], "sealed")

    def test_schema_lookup_and_execution_stay_on_the_same_instance(self):
        work = self.runtime.handle(self.work_id, actor=self.main)
        spec = work.extension_schema("note")
        self.assertTrue(spec["params"]["text"]["required"])
        self.assertIn("instance_id", spec["options"])
        options = ExecutionOptions(request_id="switch", expected_revision=self.created["revision"])
        move = Request("transition", {"architecture": "minimal", "name": "new", "reason": "evaluate"})
        with patch.object(type(work), "extension_schema", return_value=spec):
            work.execute(move, options=options)
            error = self.step("coord", "note", "--text", "old", expected=2)
            self.assertIn("instance changed", error)
        self.assertEqual(self.step("coord", "inspect")["coord"]["notes"], [])
        self.assertEqual(work.extension_schema("inspect", stage="s1")["instance_id"], spec["instance_id"])
        self.assertNotEqual(work.extension_schema("note")["instance_id"], spec["instance_id"])
        bad = self.runtime.handle(self.work_id, actor=Actor(assignment_id="missing", member_key="wrong"))
        with self.assertRaises(PermissionDenied):
            bad.extension_schema("note")

    def test_extension_receipt_remains_available_after_completion(self):
        command = ["coord", "note", "--text", "committed", "--request-id", "one"]
        first = self.step(*command)
        self.handle.execute(Request("evidence", {"criterion": "find duplicates", "basis": "checked"}))
        self.assertTrue(self.handle.execute(Request("finish"))["ready"])
        self.assertNotIn("coord:note", self.handle.describe()["actions"])
        replay = self.step(*command)
        self.assertTrue(replay["reused"])
        self.assertEqual(replay["committed_revision"], first["revision"])
        self.step("coord", "note", "--text", "new", expected=2)
        self.assertEqual(self.step("coord", "inspect")["coord"]["notes"], ["committed"])

    def test_architecture_parameter_names_are_independent_of_cli_options(self):
        folder = self.root / "models/flow"
        shutil.copytree(PACKAGE / "tests/catalog/flow", folder)
        manifest = folder / "architecture.json"
        schema = json.loads(manifest.read_text())
        fields = {"check": "manual", "request-id": "business", "help": "hint", "stage": "review"}
        schema["actions"]["note"]["params"].update({name: {"required": True} for name in fields})
        manifest.write_text(json.dumps(schema))
        self.configure(architectures="models")
        self.start()
        project = Project(self.root)
        runtime = Runtime(project, partial(Architecture, project=project))
        work = runtime.open(self.work_id, actor=Actor(Host("codex", project).environment))
        request = Request("coord:note", {"text": "saved", **fields})
        work.execute(request, options=ExecutionOptions(request_id="first"))
        flags = [arg for key, value in fields.items() for arg in ("--param." + key, value)]
        result = self.step("coord", "note", "--text", "saved", *flags, "--request-id", "first")
        self.assertTrue(result["reused"])
        self.assertEqual(result["coord"], request.params)

    def test_structured_failures_leave_the_work_item_untouched(self):
        handle = self.handle
        with self.assertRaises(PermissionDenied) as caught:
            self.runtime.open(self.work_id, actor=Actor(assignment_id="missing", member_key="wrong"))
        self.assertEqual(caught.exception.action, "open")
        revision = handle.describe()["revision"]
        options = ExecutionOptions(request_id="file", expected_revision=revision)
        source = Request("add-input", {"name": "orders", "format": "csv", "path": str(self.a)})
        handle.execute(source, options=options)
        snapshot = self.root / ".trellis/work" / self.work_id / "work.json"
        before = snapshot.read_bytes()
        with self.assertRaises(RevisionConflict) as caught:
            handle.execute(self.request, options=ExecutionOptions(expected_revision=revision))
        self.assertEqual(caught.exception.expected_revision, revision)
        self.assertEqual(caught.exception.current_revision, revision + 1)
        for request, kind in ((self.request, "action"), (Request("add-input", dict(source.params, name="other")),
                                                         "parameters")):
            with self.assertRaises(RequestConflict) as caught:
                handle.execute(request, options=options)
            self.assertEqual((caught.exception.request_id, caught.exception.kind), ("file", kind))
        self.a.write_text("changed")
        with self.assertRaises(RequestConflict) as caught:
            handle.execute(source, options=options)
        self.assertEqual(caught.exception.kind, "file")
        with self.assertRaises(InvalidState) as caught:
            handle.execute(Request("delegate", dict(self.request.params, input=["orders@1"])))
        self.assertEqual((caught.exception.action, caught.exception.ref), ("delegate", "orders@1"))
        self.assertEqual(snapshot.read_bytes(), before)

    def test_concurrent_replay_through_a_shared_handle(self):
        work = self.runtime.activate(Request("activate", {"architecture": "basic", "outcome": "check"}), actor=self.main)
        handle = self.runtime.open(work["work_id"], actor=self.main)
        options = ExecutionOptions(request_id="once", expected_revision=work["revision"])
        request = Request("add-input", {"name": "orders", "format": "csv", "path": str(self.a)})
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: handle.execute(request, options=options), range(4)))
        self.assertEqual(sum(not entry["reused"] for entry in results), 1)
        self.assertEqual({entry["artifact"]["ref"] for entry in results}, {"orders@1"})
        self.assertEqual(handle.describe()["revision"], work["revision"] + 1)

    def test_concurrent_driver_output_is_scoped_to_the_calling_thread(self):
        entered = [Event(), Event()]
        release = [Event(), Event()]

        class Interleaved(Driver):
            def decide(self, view, request):
                index = int(request.params["text"])
                entered[index].set()
                if not release[index].wait(5):
                    raise ValueError("driver did not resume")
                if index == 0:
                    print("accidental driver output")
                return Decision()

        output = io.StringIO()
        with (patch.object(sys, "stdout", output), patch.object(Architecture, "driver", Interleaved),
              ThreadPoolExecutor(max_workers=2) as pool):
            first = pool.submit(self.handle.execute, Request("coord:note", {"text": "0"}))
            self.assertTrue(entered[0].wait(5))
            second = pool.submit(self.handle.execute, Request("coord:note", {"text": "1"}))
            self.assertTrue(entered[1].wait(5))
            print("host output")
            release[0].set()
            try:
                with self.assertRaisesRegex(InvalidState, "instead of printing"):
                    first.result(timeout=5)
            finally:
                release[1].set()
            self.assertEqual(second.result(timeout=5)["revision"], self.created["revision"] + 1)
            self.assertIs(sys.stdout, output)
        self.assertEqual(output.getvalue(), "host output\n")

    def test_dynamic_concurrent_replay_records_a_note_once(self):
        options = ExecutionOptions(request_id="shared", expected_revision=self.created["revision"])
        request = Request("coord:note", {"text": "once"})
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.handle.execute(request, options=options), range(4)))
        self.assertEqual(sum(not entry["reused"] for entry in results), 1)
        self.assertEqual(self.handle.execute(Request("coord:inspect"))["coord"]["notes"], ["once"])

    def test_response_loss_before_and_after_snapshot_commit(self):
        from trellis.capabilities.state import write_json

        for point in ("before", "after"):
            def interrupt(path, value):
                if path.name == "work.json" and point == "before":
                    raise InterruptedError(point)
                write_json(path, value)
                if path.name == "work.json":
                    raise InterruptedError(point)

            request = Request("coord:note", {"text": point})
            revision = self.handle.describe()["revision"]
            options = ExecutionOptions(request_id=point, expected_revision=revision)
            with patch("trellis.capabilities.state.write_json", interrupt), self.assertRaises(InvalidState):
                self.handle.execute(request, options=options)
            reopened = self.runtime.open(self.work_id, actor=self.main)
            snapshot = json.loads((self.root / ".trellis/work" / self.work_id / "work.json").read_text())
            self.assertEqual(point in snapshot["requests"], point == "after")
            state = reopened.execute(Request("coord:inspect"))["coord"]
            self.assertEqual(point in state.get("notes", []), point == "after")
            result = reopened.execute(request, options=options)
            self.assertEqual(result["reused"], point == "after")
            self.assertEqual(reopened.describe()["revision"], revision + 1)
            self.assertEqual(reopened.execute(Request("coord:inspect"))["coord"]["notes"].count(point), 1)
