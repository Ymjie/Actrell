import json
import subprocess
import time
from pathlib import Path

from cli_fixture import ProjectCase


class Goals(ProjectCase):
    def test_three_architectures_without_a_dedicated_reviewer(self):
        for arch in ("solo", "shared-work", "delegated-work"):
            with self.subTest(arch=arch):
                g = self.start(arch, "--expect", "table", "--by", "user")
                self.assertEqual(g["architecture"]["chosen_by"], "user")
                self.sources()
                actor = None
                if arch == "delegated-work":
                    self.assertIn("cannot publish", self.step("publish", "x", "x", "--format", "test", expected=2))
                    actor = self.delegate("--input", "a@1", "--input", "b@1", "--output-dir", "author")
                path = self.publish(actor=actor)["artifact"]["path"]
                with open(path) as stream:
                    rows = stream.read().splitlines()
                self.assertEqual(["01", "02", "03"], [row[:2] for row in rows])
                self.assertEqual(sum("conflict" in r for r in rows), 1)
                self.assertEqual(sum(r.count("+") + 1 for r in rows), 5)
                if actor:
                    self.handoff(actor, "table@1")
                self.evidence("table@1")
                self.assertTrue(self.step("finish", "--check", "--deliver", "table@1")["ready"])
                self.assertEqual(len(self.step("team")["team"]), int(actor is not None))
                original = self.b.read_bytes()
                self.b.write_text("02,B\n03,E\n")
                self.step("finish", "--deliver", "table@1", expected=1)
                self.b.write_bytes(original)
                self.assertEqual(self.step("finish", "--deliver", "table@1")["status"], "complete")
                self.assertEqual(self.step("resume")["status"], "complete")

    def test_live_capacity_limits_apply_to_main_and_members(self):
        self.configure(settings={"shared-work": {"max_members": 3, "member_delegation": True}})
        self.start()
        main_entry = [*self.entry, "--work", self.gid]
        main = self.call("--remaining-slots", "0", "context", "--brief", entry=main_entry)["delegation"]
        self.assertFalse(main["allowed"])
        self.assertEqual((main["remaining_slots"], main["remaining_depth"], main["project_slots"]), (0, None, 3))
        delegate = ["delegate", "member", "--question", "q", "--responsibility", "check"]
        denied = self.call("--remaining-slots", "0", *delegate, expected=2, entry=main_entry)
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

    def test_members_receive_only_explicit_child_outputs(self):
        self.configure(settings={"shared-work": {"max_members": 3, "member_delegation": True}})
        self.start()
        self.sources()
        author = self.delegate("--input", "a@1", "--output-dir", "first")
        peer = self.delegate("--output-dir", "second")
        child = self.delegate("--input", "a@1", "--output-dir", "sub", parent=author)
        self.assertFalse(self.step("--as", author, "context")["delegation"]["allowed"])
        self.assertIn("Omit --stage", self.step("--as", author, "team", "--stage", "s1", expected=2))
        self.assertIn("status --detail", self.step("team", "--stage", "missing", expected=2))
        self.publish("fleet", ("a@1",), actor=child)
        self.publish("extra", ("a@1",), actor=child)
        self.handoff(author, expected=2)
        self.handoff(child, "fleet@1", expected=2)
        self.handoff(child, "fleet@1", parent=author)
        self.assertTrue(self.handoff(child, "fleet@1", parent=author)["reused"])
        self.handoff(child, "extra@1", parent=author, expected=2)
        self.assertEqual(set(self.step("--as", author, "context")["produced"]), {"fleet@1"})
        self.assertEqual(set(self.step("--as", author, "artifacts")["artifacts"]), {"a@1", "fleet@1"})
        self.step("--as", peer, "artifacts", "--ref", "fleet@1", expected=2)
        self.publish("private", ("extra@1",), actor=author, expected=2)
        self.publish("summary", ("fleet@1",), actor=author)
        self.handoff(author, "summary@1")
        self.handoff(peer)
        self.evidence("summary@1")
        self.step("finish", "--check", "--deliver", "summary@1")
        self.a.write_text("changed")
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.assertIn("summary@1", self.step("status", "--brief")["stale"])
        self.step("finish", "--deliver", "summary@1", expected=1)

    def test_unlisted_and_wrong_sender_are_rejected(self):
        self.start("delegated-work")
        self.sources()
        author = self.delegate("--input", "a@1", "--output-dir", "first")
        self.publish("file", ("a@1",), actor=author)
        self.step("handoff", "--assignment", author, "--session-id", "impostor", "--summary", "x", expected=2)
        self.handoff(author)
        self.step("evidence", "merge", "--ref", "file@1", "--basis", "ok", expected=2)
        self.step("finish", "--deliver", "file@1", expected=1)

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
        self.step("--as", key, "context", "--wait-bound", "1", expected=2)
        self.assertEqual(self.step("cancel", "done")["status"], "cancelled")

    def test_board_and_facts_are_atomic_and_queries_are_readonly(self):
        self.start()
        member = self.delegate("--output-dir", "part")
        self.step("--as", member, "delegate", "member", "--responsibility", "q", "--question", "q", expected=2)
        item = self.step("work", "offer", "do it")["work"]["item"]
        cmd = self.member_command(member, "work", "claim", item)
        executions = [
            subprocess.Popen(cmd, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)
        ]
        for process in executions:
            process.communicate(timeout=10)
        self.assertEqual(sorted(p.returncode for p in executions), [0, 2])
        self.step("--as", member, "work", "message", "main", "hello")
        self.assertEqual(self.step("work", "list", "--since", "2")["work"]["events"][0]["text"], "hello")
        question = self.step("--as", member, "work", "challenge", "why")["work"]["item"]
        self.step("--as", member, "work", "resolve", question, "not mine", expected=2)
        self.handoff(member, verdict="partial")
        self.assertEqual(self.step("work", "list")["work"]["items"][item]["state"], "open")
        self.assertIn("challenge", str(self.step("finish", "--check", expected=1)))
        self.step("work", "resolve", question, "done")
        fact = self.step("coord", "facts", "add", "sample", "--status", "open", "--json")
        before = self.step("status", "--brief")["revision"]
        self.assertEqual(self.step("coord", "facts", "list", "--json"), [fact])
        self.assertEqual(self.step("coord", "questions")["coord"], [fact])
        self.assertEqual(self.step("work", "list")["revision"], before)
        self.assertEqual(self.step("finish", "--check", expected=1)["revision"], before)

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
        challenge = self.step("work", "challenge", "check")["work"]["item"]
        self.step(*move, "--check", expected=1)
        self.step("work", "resolve", challenge, "checked")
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

    def test_only_current_or_carried_files_require_selection(self):
        self.start("shared-work")
        self.sources()
        self.publish("draft")
        self.assertIn("select file versions", str(self.step("finish", "--check", expected=1)["gaps"]))

        carry = [
            "transition", "--name", "readback", "--architecture", "solo", "--reason", "inspect", "--carry", "draft@1"
        ]
        revision = self.step(*carry, "--check")["revision"]
        self.step("--revision", str(revision), *carry, "--request-id", "readback")
        self.assertIn("select file versions", str(self.step("finish", "--check", expected=1)["gaps"]))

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

    def test_native_goal_boundary(self):
        self.start("solo")
        self.assertEqual(self.step("native", "create")["call"]["execution"], "proposal")
        self.step("native", "bind", "--id", "native1")
        self.step("native", "complete", "--id", "native1", expected=2)
        self.evidence()
        self.step("finish")
        self.assertEqual(self.step("native", "complete", "--id", "native1")["call"]["execution"], "proposal")
