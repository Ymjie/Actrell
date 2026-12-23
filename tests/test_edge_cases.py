"""Exercise release boundaries through public CLI commands in disposable projects."""

import json
import subprocess
from pathlib import Path

from cli_fixture import ProjectCase


class EdgeCases(ProjectCase):
    def test_input_request_identity_includes_the_resolved_path(self):
        self.start("solo")
        command = ["add-input", "a", self.a.name, "--format", "csv/v1", "--request-id", "original"]
        first = self.step(*command)
        equivalent = command.copy()
        equivalent[2] = str(self.a)
        self.assertTrue(self.step(*equivalent)["reused"])
        alternative = self.work / self.a.name
        alternative.write_bytes(self.a.read_bytes())
        result = subprocess.run(
            [*self.entry, "--goal", self.gid, *command], cwd=self.work, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("conflicting request ID", result.stderr)
        self.assertEqual(self.step("status")["revision"], first["revision"])

    def test_activate_provides_a_workspace_ready_for_files(self):
        result = self.call("activate", "--outcome", "merge", "--architecture", "solo")
        work = Path(result["workspace"])
        self.assertEqual(work, self.root / "work" / result["goal_id"])
        self.assertTrue(work.is_dir())
        (work / "draft.txt").write_text("existing work")
        result = self.call("activate", "--outcome", "revisit", "--architecture", "solo", "--workspace", str(work))
        self.assertEqual(result["workspace"], str(work))
        self.assertEqual((work / "draft.txt").read_text(), "existing work")

    def test_members_can_reuse_a_batch_id_in_their_own_scope(self):
        self.start("shared-work")
        self.sources()
        actor_flags = []
        for name in ("first", "second"):
            actor = self.delegate("--input", "a@1", "--output-dir", name)
            flags = ("--as", actor)
            output = self.work / name
            output.mkdir()
            (output / "part.csv").write_text(name)
            rows = [{"name": name, "path": "part.csv", "format": "csv", "sources": ["a@1"]}]
            response = self.step(*flags, "publish", "--batch", "-", "--request-id", "batch-1", stdin=json.dumps(rows))
            self.assertEqual(response["results"][0]["ref"], f"{name}@1")
            actor_flags.append((flags, [{**rows[0], "path": str(output / "part.csv")}]))
        for flags, rows in actor_flags:
            response = self.step(*flags, "publish", "--batch", "-", "--request-id", "batch-1", stdin=json.dumps(rows))
            self.assertTrue(response["reused"])

    def test_expected_spelling_is_reserved_before_a_batch_commits(self):
        self.start("solo", "--expect", "Report")
        self.sources()
        batch = [
            {"name": "draft", "path": "draft.csv", "format": "csv", "sources": ["a@1"]},
            {"name": "report", "path": "result.csv", "format": "csv", "sources": ["draft@1"]},
        ]
        for row in batch:
            (self.work / row["path"]).write_text("01,A\n")
        cmd = ["publish", "--batch", "-", "--request-id", "report"]
        self.assertIn("[1]", self.step(*cmd, stdin=json.dumps(batch), expected=2))
        self.assertEqual(self.step("artifacts", "--detail")["latest"], {"a": "a@1", "b": "b@1"})
        batch[1]["name"] = "Report"
        self.step(*cmd, stdin=json.dumps(batch))
        self.evidence("Report@1")
        self.step("finish", "--deliver", "Report@1")

    def test_original_cannot_occupy_expected_output_name(self):
        self.start("solo", "--expect", "table")
        self.step("add-input", "table", str(self.a), "--format", "csv", expected=2)
        self.assertEqual(self.step("status", "--brief")["revision"], 1)
        self.sources()
        self.publish()
        self.evidence("table@1")
        self.step("finish", "--deliver", "table@1")

    def test_receipt_id_is_canonical_across_reservation_recovery_and_finish(self):
        self.start("solo", "--delivery-dir", "output")
        self.sources()
        self.publish()
        self.evidence("table@1")
        cmd = ["deliver", "--ref", "table@1", "--request-id"]
        self.step(*cmd, "   ", expected=2)
        self.assertEqual(self.step("status", "--detail")["deliveries"], {})
        sent = self.step(*cmd, "  release  ")
        self.assertEqual(sent["receipt"]["request_id"], "release")
        replay = self.step(*cmd, "release")
        self.assertTrue(replay["reused"])
        self.assertEqual(replay["revision"], sent["revision"])
        self.assertEqual(self.step("resume")["pending_deliveries"], [])
        self.step("finish", "--delivery", " release ")

    def test_receipt_evidence_covers_selected_versions_and_tracks_rework(self):
        self.start("delegated-work", "--expect", "Apart", "--delivery-dir", "delivery")
        self.sources()
        member = self.delegate("--input", "a@1", "--input", "b@1", "--output-dir", "parts")
        self.publish("Apart", ("a@1",), actor=member)
        self.publish("Bpart", ("b@1",), actor=member)
        self.handoff(member, "Apart@1", "Bpart@1")
        whole = ["evidence", "merge", "--basis", "both checked", "--receipt", member, "--request-id", "parts"]
        evidence = self.step(*whole)["evidence"]
        self.assertEqual(set(evidence["digests"]), {"Apart@1", "Bpart@1"})
        selection = ["--deliver", "Apart@1", "--deliver", "Bpart@1"]
        self.assertTrue(self.step("status", *selection)["content_ready"])
        self.assertTrue(self.step("finish", "--check", *selection, expected=1)["content_ready"])
        self.assertTrue(self.step(*whole)["valid"])
        scoped = [
            "evidence", "merge", "--basis", "A checked", "--ref", "Apart@1", "--receipt", member, "--request-id", "A"
        ]
        self.step(*scoped)
        self.b.write_text("02,B\n03,E\n")
        self.step("add-input", "b", str(self.b), "--format", "csv/v1")
        self.assertEqual(self.step("status", "--brief")["stale"], ["Bpart@1"])
        self.assertFalse(self.step(*whole)["valid"])
        self.assertTrue(self.step(*scoped)["valid"])
        self.step(*whole[:-1], "recheck", expected=2)
        self.step("finish", "--check", "--deliver", "Bpart@1", expected=1)
        self.step("deliver", "--ref", "Apart@1", "--request-id", "release")
        self.step("finish", "--delivery", "release")

    def test_accepts_only_current_output_when_input_changes_before_handoff(self):
        self.start("delegated-work", "--expect", "Apart")
        self.sources()
        member = self.delegate("--input", "a@1", "--input", "b@1", "--output-dir", "parts")
        self.publish("Apart", ("a@1",), actor=member)
        self.publish("Bpart", ("b@1",), actor=member)
        self.b.write_text("02,B\n03,E\n")
        self.step("add-input", "b", str(self.b), "--format", "csv/v1")

        self.handoff(member, "Apart@1", "Bpart@1", expected=2)
        result = self.handoff(member, "Apart@1")
        self.assertFalse(result["stale"])
        self.assertEqual(list(result["reply"]["artifacts"]), ["Apart@1"])
        self.assertFalse(self.step("team")["team"][0]["stale"])
        self.evidence("Apart@1")
        self.step("finish", "--deliver", "Apart@1")

    def test_replacement_reads_previous_version_without_making_it_a_source(self):
        self.start("delegated-work", "--expect", "table")
        self.sources()
        first = self.delegate("--input", "a@1", "--output-dir", "original")
        self.publish("table", ("a@1",), actor=first)
        self.handoff(first, "table@1")
        next_author = self.delegate("--input", "table@1", "--supersede", "table@1", "--output-dir", "revision")
        self.assertIn("table@1", self.step("--as", next_author, "context")["inputs"])
        self.publish("table", ("table@1",), actor=next_author, expected=2)
        replacement = self.publish("table", (), actor=next_author)
        self.assertEqual(replacement["artifact"]["sources"], [])
        self.step("--as", next_author, "artifacts", "--ref", "a@1", expected=2)
        self.handoff(next_author, "table@2")
        updated = self.step("artifacts", "--detail", "--ref", "table@2")["artifacts"]["table@2"]
        self.assertEqual(updated["actor"], next_author)
        self.assertEqual(updated["previous"], "table@1")
        self.assertEqual(updated["sources"], ["a@1"])
        self.evidence("table@2")
        self.step("finish", "--check", "--deliver", "table@2")
        self.a.write_text("01,Z\n02,B\n03,C\n")
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.assertIn("table@2", self.step("status", "--brief")["stale"])
        self.step("finish", "--deliver", "table@2", expected=1)

    def test_two_superseded_inputs_preserve_independent_provenance_on_repeat_edits(self):
        self.start("delegated-work", "--expect", "table", "--expect", "book")
        self.sources()
        first = self.delegate("--input", "a@1", "--input", "b@1", "--output-dir", "original")
        self.publish("table", ("a@1",), actor=first)
        self.publish("book", ("b@1",), actor=first)
        self.handoff(first, "table@1", "book@1")
        both = ["--input", "table@1", "--supersede", "table@1", "--input", "book@1", "--supersede", "book@1"]
        author = self.delegate(*both, "--output-dir", "revision")
        self.publish("table", (), actor=author)
        self.publish("book", (), actor=author)
        self.publish("table", (), actor=author, file="v3.csv")
        self.handoff(author, "table@3", "book@2")
        artifacts = self.step("artifacts", "--ref", "table@3", "--ref", "book@2")["artifacts"]
        self.assertEqual(artifacts["table@3"]["sources"], ["a@1"])
        self.assertEqual(artifacts["book@2"]["sources"], ["b@1"])
        self.evidence("table@3", "book@2")
        self.step("finish", "--deliver", "table@3", "--deliver", "book@2")

    def test_parent_can_assign_its_draft_and_accept_a_child_result(self):
        self.configure(settings={"shared-work": {"member_delegation": True}})
        self.start("shared-work", "--expect", "final")
        self.sources()
        author = self.delegate("--input", "a@1", "--output-dir", "author")
        self.publish("draft", ("a@1",), actor=author)
        child = self.delegate("--input", "draft@1", "--output-dir", "child", parent=author)
        self.step("--as", child, "artifacts", "--ref", "a@1", expected=2)
        self.publish("detail", ("draft@1",), actor=child)
        self.handoff(child, "detail@1", parent=author)
        self.publish("final", ("detail@1",), actor=author)
        self.handoff(author, "final@1", expected=2)
        self.handoff(author, "draft@1", "final@1")
        self.evidence("final@1")
        self.step("finish", "--check", "--deliver", "final@1")
        self.a.write_text("01,Z\n02,B\n03,C\n")
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.assertEqual(set(self.step("status", "--brief")["stale"]), {"draft@1", "detail@1", "final@1"})
        self.step("finish", "--deliver", "final@1", expected=1)

    def test_member_can_use_main_draft_then_main_accepts_the_result(self):
        self.start("shared-work", "--expect", "final")
        self.sources()
        self.publish("draft", ("a@1",))
        member = self.delegate("--input", "draft@1", "--output-dir", "member")
        self.publish("detail", ("draft@1",), actor=member)
        self.handoff(member, "detail@1")
        self.publish("final", ("detail@1",))
        self.evidence("final@1")
        self.step("finish", "--check", "--deliver", "final@1")
        self.publish("draft", ("a@1",), file="new.csv")
        self.assertEqual(set(self.step("status", "--brief")["stale"]), {"detail@1", "final@1"})
        self.step("finish", "--check", "--deliver", "final@1", expected=1)
