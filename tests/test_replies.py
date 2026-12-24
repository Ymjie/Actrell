"""An original turn, an artifact and a parent's decision are independent facts."""

import json
from functools import partial

from cli_fixture import ProjectCase
from trellis.catalog import Architecture, Project
from trellis.capabilities import PermissionDenied
from trellis.kernel.policy import kernel_view
from trellis.capabilities.assembly.state import Store
from trellis.hosts import Host


def sender(actor):
    return ["--assignment", actor, "--session-id", "session-" + actor]


def receive(actor, turn="one", message="original"):
    return ["receive", *sender(actor), "--turn-id", turn, "--message", message]


class Replies(ProjectCase):
    def setUp(self):
        super().setUp()
        project = Project(self.root)
        self.host = Host("codex", project)
        self.model = partial(Architecture, project=project)

    def test_turn_identity_and_snapshot_bound_text_acceptance(self):
        self.start()
        self.sources()
        actor = self.delegate("--input", "a@1")
        text = "  first line\nsecond line\n"
        turn = self.host.receive_reply(self.work_id, self.model, actor, "session-" + actor, "one", text,
                                       request_id="first-turn")
        original = turn["reply"]
        self.assertEqual(original["inputs"], ["a@1"])
        self.assertEqual((original["message"], original["source"]), (text, "host"))
        retry = self.step(*receive(actor, message="-"), "--request-id", "first-turn", stdin=text)
        self.assertTrue(retry["reused"])
        self.assertEqual(retry["reply"], original)
        repeated = self.step(*receive(actor, message="-"), stdin=text)
        self.assertTrue(repeated["reused"])
        self.assertEqual(repeated["revision"], turn["revision"])
        self.assertEqual(repeated["reply"], original)
        self.step(*receive(actor), expected=2)
        self.step(*receive(actor, "empty", "  "), expected=2)
        self.assertFalse(self.step("resume")["accepted"])

        self.a.write_text("new")
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.step("coord", "grant", "--assignment", actor, "--input", "a@2")
        handoff = ["handoff", *sender(actor), "--verdict", "accepted", "--reply-id"]
        self.step(*handoff, original["reply_id"], expected=2)
        current = self.step(*receive(actor, "two", text))["reply"]
        self.assertNotEqual(current["reply_id"], original["reply_id"])
        self.assertEqual(current["inputs"], ["a@2"])
        self.handoff(actor, expected=2)
        decision = self.step(*handoff, current["reply_id"], "--summary", "checked")["reply"]
        self.assertEqual(decision["summary"], "checked")
        self.assertEqual(decision["reply_id"], current["reply_id"])
        self.step("evidence", "merge", "--receipt", actor, "--basis", "review")
        self.step("finish", "--check")
        store = Store(self.host.environment, self.work_id, self.model)
        view = kernel_view(store.load())
        selected = view.ext("delegation").replies[view.ext("delegation").assignments[actor].reply.reply_id]
        self.assertEqual((selected.message, selected.turn_id, selected.inputs), (text, "two", ("a@2",)))
        with self.assertRaises(TypeError):
            view.ext("delegation").replies[selected.reply_id] = None
        self.a.write_text("later")
        self.step("finish", "--check", expected=1)

    def test_concurrent_receipt_then_selection_of_one_file(self):
        self.start("author")
        self.sources()
        spec = {"name": "table", "path": "table.csv", "format": "csv/v1"}
        writer = self.delegate("--input", "a@1", "--output-dir", "files", "--output", json.dumps(spec))
        request = [*receive(writer), "--request-id", "notice"]
        cmd = [*self.entry, "--work", self.work_id, *request]
        events = self.race(cmd, cmd)
        for event in events:
            self.assertEqual(event.returncode, 0, event.stderr)
        replies = [json.loads(event.stdout) for event in events]
        self.assertEqual(replies[0]["reply"], replies[1]["reply"])
        self.assertEqual(sum(item["reused"] for item in replies), 1)
        key = replies[0]["reply"]["reply_id"]
        pending = self.step("status")["assignment_progress"][writer]
        self.assertEqual(pending["progress"], "replied")
        self.assertEqual(pending["missing_outputs"], ["table"])
        self.publish("table", ("a@1",), actor=writer)
        self.assertEqual(self.step("team")["team"][0]["progress"], "awaiting-handoff")
        self.publish("extra", ("a@1",), actor=writer)
        self.assertEqual(list(self.step("resume")["replies"]), [key])
        accept = ["handoff", *sender(writer), "--reply-id", key, "--ref", "table@1", "--verdict", "accepted"]
        cmd = [*self.entry, "--work", self.work_id, *accept, "--request-id", "accept"]
        results = self.race(cmd, cmd)
        for result in results:
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum(json.loads(r.stdout)["reused"] for r in results), 1)
        self.assertTrue(self.step(*accept)["reused"])
        self.assertEqual(self.step("team")["team"][0]["accepted_refs"], ["table@1"])
        self.step("evidence", "merge", "--ref", "extra@1", "--basis", "wrong", expected=2)
        self.assertTrue(self.step(*request)["reused"])

    def test_inline_handoff_is_atomic_and_a_late_message_is_trace_only(self):
        self.start()
        self.sources()
        writer = self.delegate("--input", "a@1", "--output-dir", "files")
        self.publish("table", ("a@1",), actor=writer)
        accept = ["handoff", *sender(writer), "--verdict", "accepted", "--ref", "table@1",
                  "--message", "done", "--turn-id", "one", "--summary", "verified"]
        path = self.directory / "work.json"
        before = path.read_bytes()
        preview = self.step(*accept, "--check")
        self.assertEqual([c["event"] for c in preview["changes"]], ["reply-received", "returned"])
        self.a.write_text("changed")
        self.step(*accept, expected=2)
        self.assertEqual(before, path.read_bytes())
        self.a.write_text("01,A\n02,B\n03,C\n")
        accepted = self.step(*accept)["reply"]
        self.assertEqual(accepted["reply_id"], preview["reply"]["reply_id"])
        self.evidence("table@1")
        self.step("finish", "--deliver", "table@1")
        before = self.step("resume")
        late = self.step(*receive(writer, "two", "after completion"))["reply"]
        self.assertTrue(late["late"])
        after = self.step("resume")
        self.assertEqual(before["stages"], after["stages"])
        self.assertEqual(before["completion"], after["completion"])
        self.assertEqual(after["assignments"][writer]["reply"], accepted)
        self.assertEqual(after["replies"][accepted["reply_id"]]["message"], "done")

    def test_sender_parent_and_assignment_are_verified(self):
        self.configure(settings={"flow": {"member_delegation": True}})
        self.start()
        parent = self.delegate()
        child = self.delegate(parent=parent)
        sibling = self.delegate()
        unbound = self.delegate(bind=False)
        self.step(*receive(unbound), expected=2)
        self.step(*receive(child), expected=2)
        self.step("--as", sibling, *receive(child), expected=2)
        self.step("--as", parent, *receive(child), "--session-id", "other", expected=2)
        key = self.members[parent][-1].split("=", 1)[1]
        message = self.host.receive_reply(self.work_id, self.model, child, "session-" + child, "one", "done",
                                          parent_id=parent, member_key=key)["reply"]
        self.assertFalse(self.step("--as", sibling, "team", "--detail")["replies"])
        self.assertEqual(self.step("--as", parent, "team", "--detail")["replies"], {message["reply_id"]: message})
        self.step("handoff", *sender(sibling), "--reply-id", message["reply_id"], expected=2)
        self.step("--as", parent, "handoff", *sender(child), "--reply-id", message["reply_id"],
                  "--verdict", "accepted")
        self.assertIn(child, self.step("resume")["accepted"])

    def test_host_can_trace_a_late_child_turn_after_parent_and_stage_close(self):
        self.configure(settings={"flow": {"member_delegation": True}})
        self.start()
        parent = self.delegate()
        child = self.delegate(parent=parent)
        sibling = self.delegate()
        self.handoff(child, parent=parent)
        self.handoff(parent)
        self.handoff(sibling)
        revision = self.step("status")["revision"]
        self.step("--revision", str(revision), "transition", "--architecture", "basic",
                  "--reason", "sign off", "--name", "next", "--request-id", "next")
        self.evidence()
        self.step("finish")
        before = self.step("resume")

        def notify(actor, session_id="session-" + child, **options):
            key = self.members[actor][-1].split("=", 1)[1]
            return self.host.receive_reply(self.work_id, self.model, child, session_id, "late", "more detail",
                                           parent_id=actor, member_key=key, **options)

        self.step("--as", parent, *receive(child, "late", "more detail"), expected=2)
        with self.assertRaises(PermissionDenied):
            notify(sibling)
        with self.assertRaises(PermissionDenied):
            notify(parent, session_id="wrong")
        preview = notify(parent, check=True)
        self.assertEqual(preview["changes"][0]["stage"], "s1")
        self.assertEqual(preview["changes"][0]["event"], "late-reply")
        self.assertEqual(self.step("resume")["revision"], before["revision"])
        notice = notify(parent, request_id="late-child")
        self.assertTrue(notice["reply"]["late"])
        self.assertEqual(notice["reply"]["source"], "host")
        self.assertTrue(notify(parent, request_id="late-child")["reused"])
        self.assertTrue(notify(parent)["reused"])
        after = self.step("resume")
        self.assertEqual(after["revision"], before["revision"] + 1)
        self.assertEqual(after["assignment_progress"][child]["late_reply_ids"], [notice["reply"]["reply_id"]])
        for field in ("assignments", "stages", "completion", "accepted"):
            self.assertEqual(after[field], before[field])
        self.assertTrue(self.step("--as", parent, "context")["stop"])

    def test_resume_tracks_originals_publications_and_decisions_in_either_order(self):
        self.start("author")
        self.sources()
        reader = self.delegate("--input", "a@1")
        writer = self.delegate("--input", "b@1", "--output-dir", "files")
        self.assertEqual(self.step("status")["assignment_progress"][reader]["progress"], "running")
        self.publish("report", ("b@1",), actor=writer)
        text = self.step(*receive(reader))["reply"]
        progress = self.step("resume")["assignment_progress"]
        self.assertEqual(progress[reader]["reply_ids"], [text["reply_id"]])
        self.assertFalse(progress[reader]["published_refs"])
        self.assertFalse(progress[writer]["reply_ids"])
        self.assertEqual(progress[writer]["published_refs"], ["report@1"])
        self.assertEqual(progress[writer]["progress"], "published")
        reply = self.step(*receive(writer))["reply"]
        self.step("handoff", *sender(writer), "--reply-id", reply["reply_id"], "--summary", "approved",
                  "--ref", "report@1", "--verdict", "accepted")
        restored = self.call("--work", self.work_id, "resume", entry=self.entry)
        accepted = restored["assignment_progress"][writer]
        self.assertEqual(accepted["accepted_refs"], ["report@1"])
        self.assertEqual(accepted["progress"], "accepted")
        self.assertEqual(restored["replies"][accepted["selected_reply_id"]], reply)
        self.assertEqual(restored["assignments"][writer]["reply"]["summary"], "approved")
        self.assertEqual(restored["assignment_progress"][reader]["progress"], "awaiting-handoff")
        self.assertTrue(self.step("--as", writer, "context")["stop"])

    def test_closed_tasks_stop_and_late_turns_cannot_change_the_sealed_instance(self):
        self.start()
        winner, other, withdrawn = self.delegate(), self.delegate(), self.delegate()
        self.handoff(winner)
        self.step("withdraw", *sender(withdrawn), "--reason", "no longer needed")
        self.step("coord", "choose", "--winner", winner)
        state = self.step("status")
        self.assertEqual(state["assignment_progress"][other]["progress"], "pending-cleanup")
        self.assertEqual(state["assignment_progress"][withdrawn]["progress"], "withdrawn")
        self.step("--revision", str(state["revision"]), "transition", "--architecture", "basic",
                  "--name", "new", "--reason", "continue", "--request-id", "switch")
        sealed = self.step("status", "--stage", "s1")["stage"]
        for actor in (other, withdrawn):
            stopped = self.step("--as", actor, "context", "--brief", "--since", "{}")
            self.assertTrue(stopped["stop"])
            self.assertFalse(stopped["actions"])
            self.assertNotIn("inputs", stopped)
            self.assertTrue(stopped["reason"])
            command = [*receive(actor), "--request-id", "late-" + actor]
            late = self.step(*command)["reply"]
            self.assertTrue(late["late"])
            self.assertTrue(self.step(*command)["reused"])
            self.assertIn(late["reply_id"], self.step("team", "--stage", "s1", "--detail")["replies"])
            self.assertNotIn(actor, self.step("resume")["accepted"])
        self.assertEqual(sealed, self.step("status", "--stage", "s1")["stage"])
