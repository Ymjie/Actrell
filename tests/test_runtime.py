"""Pure Python lifecycle with injected project, loader and host environment."""

from functools import partial
from pathlib import Path

from cli_fixture import ProjectCase
from trellis.cli.models import Architecture
from trellis.cli.project import Project
from trellis.core import Actor, ExecutionOptions, InvalidRequest, PermissionDenied, Request, Runtime
from trellis.hosts import Host


class RuntimeTests(ProjectCase):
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

    def test_capabilities_and_bad_options(self):
        limited = self.runtime.open(self.work_id, actor=Actor(self.main.host, remaining_slots=0))
        self.assertIn("delegate", limited.describe()["blocked"])
        with self.assertRaises(PermissionDenied):
            limited.describe("delegate")
        for options in ({"check": 1}, {"expected_revision": True}, {"stage": ""}, {"request_id": []}):
            with self.assertRaises(InvalidRequest):
                ExecutionOptions(**options)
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
