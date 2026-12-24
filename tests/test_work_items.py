import json
import subprocess
import time
from pathlib import Path

from cli_fixture import ProjectCase


class WorkItems(ProjectCase):
    def test_delegated_work_selects_only_versions_accepted_from_the_bound_member(self):
        self.start("delegated-work")
        self.sources()
        self.assertIn("cannot publish", self.step("publish", "x", "x", "--format", "test", expected=2))
        writer = self.delegate("--input", "a@1", "--output-dir", "part")
        self.publish("table", ("a@1",), actor=writer)
        self.publish("extra", ("a@1",), actor=writer)
        error = self.step("handoff", "--assignment", writer, "--session-id", "impostor", "--summary", "x", expected=2)
        self.assertIn("session does not match the bound assignment", error)
        self.handoff(writer, "table@1")
        self.step("evidence", "merge", "--ref", "extra@1", "--basis", "ok", expected=2)
        rejected = self.step("finish", "--deliver", "extra@1", expected=1)
        self.assertIn("extra@1: use an accepted member output from this stage", rejected["gaps"])
        brief = self.step("artifacts", "--ref", "table@1")["artifacts"]["table@1"]
        self.assertEqual(brief, {"actor": writer, "sources": ["a@1"], "stale": False, "accepted": True})
        self.assertIn("path", self.step("artifacts", "--detail", "--ref", "table@1")["artifacts"]["table@1"])
        self.evidence("table@1")
        summary = self.step("status")
        detail = self.step("status", "--detail")
        self.assertEqual(summary["revision"], detail["revision"])
        self.assertNotIn("evidence", summary)
        self.assertTrue(detail["evidence"])
        finished = self.step("finish", "--deliver", "table@1")
        self.assertEqual(finished["acceptance_receipts"], [writer])

    def test_live_capacity_limits_apply_to_main_and_members(self):
        self.configure(settings={"shared-work": {"max_members": 3, "member_delegation": True}})
        self.start()
        main = self.step("--remaining-slots", "0", "context", "--brief")["delegation"]
        self.assertFalse(main["allowed"])
        self.assertEqual((main["remaining_slots"], main["remaining_depth"], main["project_slots"]), (0, None, 3))
        delegate = ["delegate", "member", "--question", "q", "--responsibility", "check"]
        denied = self.step("--remaining-slots", "0", *delegate, expected=2)
        self.assertIn("zero remaining_slots", denied)

        parent = self.delegate()
        member_entry = self.member_command(parent)
        unknown = self.step("--as", parent, "context", "--brief")["delegation"]
        self.assertTrue(unknown["allowed"])
        self.assertIsNone(unknown["remaining_depth"])
        for field in ("slots", "depth"):
            option = "--remaining-" + field
            view = self.call(option, "0", "context", "--brief", entry=member_entry)["delegation"]
            self.assertFalse(view["allowed"])
            self.assertEqual(view["remaining_" + field], 0)
            self.assertIn("zero remaining_" + field, self.call(option, "0", *delegate, expected=2, entry=member_entry))
            self.assertIn("nonnegative", self.call(option, "-1", "context", expected=2, entry=member_entry))
        self.assertEqual(len(self.step("team")["team"]), 1)
        result = self.call("--remaining-depth", "1", "--remaining-slots", "1", *delegate, entry=member_entry)
        self.assertEqual(result["assignment"]["parent"], parent)
        self.assertNotIn("call", result)

    def test_wait_binding_timeout_and_withdrawal(self):
        self.start()
        self.sources()
        result = self.step("delegate", "member", "--input", "a@1", "--question", "x", "--responsibility", "x")
        self.assertNotIn(str(self.a), json.dumps(result["call"]))
        key = result["assignment"]["assignment_id"]
        self.assertEqual(self.step("--as", key, "context", "--wait-bound", "0.05", expected=1)["pending"], "bind")
        self.step("--as", key, "context", "--wait-bound", "nan", expected=2)
        cmd = self.member_command(key, "context", "--wait-bound", "3")
        with subprocess.Popen(cmd, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as waiting:
            time.sleep(0.15)
            self.step("bind", "--assignment", key, "--session-id", "id")
            out, err = waiting.communicate(timeout=5)
            self.assertEqual(waiting.returncode, 0, err)
            self.assertIn("a@1", json.loads(out)["inputs"])
        self.assertEqual(self.step("resume", "--no-live-sessions")["unconfirmed_sessions"], ["id"])
        self.assertEqual(self.step("cancel", "stop")["status"], "cancelling")
        self.step("session", "message", "--message", "do more", "--assignment", key, expected=2)
        self.assertEqual(self.step("session", "interrupt", "--assignment", key)["call"]["execution"], "proposal")
        self.step("withdraw", "--assignment", key, "--session-id", "id", "--reason", "ended")
        stopped = self.step("--as", key, "context", "--wait-bound", "1")
        self.assertTrue(stopped["stop"])
        self.assertEqual(stopped["reason"], "ended")
        self.assertEqual(self.step("cancel", "done")["status"], "cancelled")

    def test_stages_keep_provenance_preflight_and_retry(self):
        self.start("shared-work", "--require", "delegation", "--expect", "final")
        self.sources()
        req = self.delegate("--input", "a@1", "--output-dir", "first")
        self.publish("analysis", ("a@1",), actor=req)
        move = [
            "transition",
            "--architecture",
            "delegated-work",
            "--name",
            "release",
            "--reason",
            "signoff",
            "--carry",
            "analysis@1",
        ]
        self.step(*move, "--check", expected=1)
        original_reply = self.handoff(req, "analysis@1")["reply"]
        self.step("note", "--text", "checked")
        rev = self.step(*move, "--check")["revision"]
        commit = ["--revision", str(rev), *move, "--request-id", "switch"]
        self.step("--revision", "1", *move, "--request-id", "switch", expected=2)
        first = self.step(*commit)
        self.assertEqual(first["current_stage"], "s2")
        self.assertTrue(self.step(*commit)["reused"])
        self.step(*commit, "--carry", "a@1", expected=2)
        replay = self.handoff(req, "analysis@1")
        self.assertTrue(replay["reused"])
        self.assertEqual((replay["stage"], replay["reply"], replay["revision"]), ("s1", original_reply, first["revision"]))
        self.handoff(req, "analysis@1", expected=2, verdict="partial")
        bound = ["bind", "--assignment", req, "--session-id", "session-" + req]
        self.assertTrue(self.step(*bound)["reused"])
        self.step(*bound, "--thread-id", "different", expected=2)
        self.step("session", "wait", "--assignment", req, expected=2)
        duplicate = self.step(
            "transition", "--architecture", "solo", "--name", " release ", "--reason", "duplicate", "--check",
            expected=1,
        )
        self.assertIn("choose a new stage name", duplicate["gaps"])
        self.step("publish", "attempt", "wrong", "--format", "txt", expected=2)
        second = self.delegate("--input", "analysis@1", "--output-dir", "sign")
        self.publish("final", ("analysis@1",), actor=second)
        self.handoff(second, "final@1")
        self.evidence("final@1")
        result = self.step("resume")
        self.assertEqual(result["stages"]["s1"]["status"], "sealed")
        self.assertNotEqual(result["stages"]["s1"]["instance_id"], result["stages"]["s2"]["instance_id"])
        self.step("finish", "--deliver", "final@1")

    def test_only_selected_files_require_coverage_and_stage_access(self):
        self.start("shared-work")
        self.sources()
        self.handoff(self.delegate("--input", "a@1"))
        self.publish("draft")
        self.evidence()
        self.assertTrue(self.step("finish", "--check")["ready"])

        carry = [
            "transition", "--name", "readback", "--architecture", "solo", "--reason", "inspect", "--carry", "draft@1"
        ]
        revision = self.step(*carry, "--check")["revision"]
        self.step("--revision", str(revision), *carry, "--request-id", "readback")
        self.evidence()
        self.assertTrue(self.step("finish", "--check")["ready"])

        judge = ["transition", "--name", "judgment", "--architecture", "solo", "--reason", "decide"]
        revision = self.step(*judge, "--check")["revision"]
        self.step("--revision", str(revision), *judge, "--request-id", "judgment")
        self.evidence()
        rejected = self.step("finish", "--check", "--deliver", "draft@1", expected=1)
        self.assertIn("not carried into this stage", str(rejected["gaps"]))
        self.assertEqual(self.step("finish")["status"], "complete")
        self.assertEqual(self.step("artifacts", "--detail", "--ref", "draft@1")["artifacts"]["draft@1"]["stage"], "s1")

    def test_main_can_delegate_replacement_of_a_carried_draft(self):
        self.configure(settings={"shared-work": {"max_members": 3, "member_delegation": True}})
        self.start("shared-work", "--expect", "table", "--delivery-dir", "delivery")
        self.sources()
        self.publish("table", ("a@1", "b@1"))
        self.publish("other", ("a@1",))
        delegate = ["delegate", "member", "--question", "read back", "--responsibility", "sign off"]
        reader = self.delegate("--input", "table@1", "--output-dir", "reader")
        error = self.step("--as", reader, *delegate, "--output-dir", "nested", "--supersede", "table@1", expected=2)
        self.assertIn("cannot supersede", error)
        self.handoff(reader)
        move = ["transition", "--name", "release", "--architecture", "delegated-work", "--reason", "signoff",
                "--carry", "table@1"]
        revision = self.step(*move, "--check")["revision"]
        self.step("--revision", str(revision), *move, "--request-id", "release")

        for ref in ("other@1", "a@1"):
            self.step(*delegate, "--output-dir", "invalid", "--supersede", ref, expected=2)
        member = self.delegate("--input", "table@1", "--output-dir", "ungranted")
        self.publish("table", (), actor=member, expected=2)
        self.handoff(member)

        finisher = self.delegate("--input", "table@1", "--supersede", "table@1", "--output-dir", "signoff")
        self.assertIn("table@1", self.step("--as", finisher, "context")["inputs"])
        self.publish("table", (), actor=finisher)
        self.handoff(finisher, "table@2")
        artifacts = self.step("artifacts", "--detail", "--ref", "table@1", "--ref", "table@2")["artifacts"]
        self.assertEqual(artifacts["table@1"]["actor"], "main")
        final = artifacts["table@2"]
        self.assertEqual((final["stage"], final["actor"], final["previous"]), ("s2", finisher, "table@1"))
        self.assertEqual(final["sources"], ["a@1", "b@1"])
        self.evidence("table@2")
        self.step("deliver", "--request-id", "signed", "--ref", "table@2")
        self.assertEqual(self.step("finish", "--delivery", "signed")["status"], "complete")
        self.assertEqual((self.root / "delivery/table.csv").read_bytes(), Path(final["path"]).read_bytes())

    def test_native_sync_boundary(self):
        self.start("solo")
        self.assertEqual(self.step("native", "create")["call"]["execution"], "proposal")
        self.step("native", "bind", "--id", "native1")
        self.step("native", "complete", "--id", "native1", expected=2)
        self.evidence()
        self.step("finish")
        self.assertEqual(self.step("native", "complete", "--id", "native1")["call"]["execution"], "proposal")
