import json
import os
from pathlib import Path
from unittest.mock import patch

from cli_fixture import PYTHON, ProjectCase
from trellis.capabilities.provenance import fingerprints


class Transactions(ProjectCase):
    def test_signs_batches_while_member_is_bound_and_checks_every_receipt_on_close(self):
        self.start("flow", "--delivery-dir", "delivery", "--expect", "first", "--expect", "last")
        self.sources()
        member = self.delegate("--input", "a@1", "--output-dir", "last")
        self.publish("first")
        self.evidence("first@1")
        first = ["deliver", "--request-id", "first", "--batch-dir", "one", "--ref", "first@1"]
        self.assertTrue(self.step(*first)["ready"])
        self.assertTrue(self.step(*first)["reused"])
        self.assertIn("last", str(self.step("finish", "--check", "--delivery", "first", expected=1)["gaps"]))
        self.publish("last", ("a@1",), actor=member)
        self.handoff(member, "last@1")
        self.evidence("last@1")
        self.step("deliver", "--request-id", "last", "--batch-dir", "two", "--ref", "last@1")
        selection = ["--delivery", "first", "--delivery", "last"]
        self.assertTrue(self.step("finish", "--check", *selection)["ready"])
        finished = self.step("finish", *selection)
        self.assertEqual(finished["delivery_ids"], ["first", "last"])
        brief = self.step("status", "--brief")
        self.assertEqual(brief["revision"], finished["revision"])
        self.assertEqual(brief["delivery_ids"], ["first", "last"])
        self.assertNotIn("deliveries", brief)
        receipts = self.step("status", "--detail")["deliveries"]
        for name, directory in (("first", "one"), ("last", "two")):
            ref = name + "@1"
            self.assertEqual(brief["delivery_batches"][name], {
                "directory": str(self.root / "delivery" / directory),
                "files": {ref: {"path": name + ".csv", "digest": receipts[name]["files"][ref]["digest"]}},
            })
        (self.root / "delivery/two/last.csv").write_text("modified")
        self.assertIn("last@1", str(self.step("status", "--brief")["delivery_issues"]))
        self.assertIn("last@1", str(self.step("resume")["delivery_issues"]))

    def test_chained_batch_retry_rollback_and_content_conflict(self):
        self.start("basic", "--expect", "Report")
        self.sources()
        for name in ["rank_data", "Report"]:
            (self.work / name).write_text(name)
        data = [
            {"name": "rank_data", "path": "rank_data", "format": "csv", "sources": ["a@1"]},
            {"name": "Report", "path": "Report", "format": "txt", "sources": ["rank_data@1"]},
        ]
        args = ["--revision", "3", "publish", "--batch", "-", "--request-id", "batch"]
        failed = json.loads(json.dumps(data))
        failed[1]["sources"] = ["missing@1"]
        self.assertIn("[1]", self.step(*args, stdin=json.dumps(failed), expected=2))
        self.assertEqual(self.step("artifacts")["revision"], 3)
        self.step(*args, stdin=json.dumps(data[::-1]), expected=2)
        self.step(*args, stdin='[{"name":"a","name":"b"}]', expected=2)
        result = self.step(*args, stdin=json.dumps(data))
        self.assertEqual(result["revision"], 4)
        self.assertEqual(result["results"][1]["ref"], "Report@1")
        self.assertTrue(self.step(*args, stdin=json.dumps(data))["reused"])
        equivalent = [{**row, "path": str(self.work / row["path"])} for row in data]
        replay = self.step(*args, stdin=json.dumps(equivalent))
        self.assertTrue(replay["reused"])
        self.assertEqual(replay["revision"], result["revision"])
        (self.work / "copy").write_text("Report")
        equivalent[1]["path"] = str(self.work / "copy")
        self.assertIn("conflicting request ID", self.step(*args, stdin=json.dumps(equivalent), expected=2))
        self.step(*args, stdin=json.dumps(failed), expected=2)
        self.step("publish", "report", "unused", "--format", "txt", expected=2)
        (self.work / "Report").write_text("changed")
        self.step(*args, stdin=json.dumps(data), expected=2)
        self.step("finish", "--deliver", "rank_data@1", expected=1)
        self.assertEqual(self.step("status", "--brief")["revision"], 4)

    def test_input_and_evidence_batch_are_all_or_none(self):
        self.start("basic", "--expect", "table")
        inputs = [{"name": n, "path": str(p), "format": "csv"} for n, p in [("a", self.a), ("b", self.b)]]
        self.step("add-input", "--batch", "-", "--request-id", "orig", stdin=json.dumps(inputs))
        self.publish()
        rows = [{"criterion": "merge", "basis": "five lines", "refs": ["table@1"]}]
        cmd = ["evidence", "--batch", "-", "--request-id", "ev"]
        self.step(*cmd, stdin=json.dumps(rows + [{"criterion": "bad", "basis": "x"}]), expected=2)
        self.assertEqual(self.step("status", "--detail")["evidence"], [])
        self.step(*cmd, stdin=json.dumps(rows))
        self.assertTrue(self.step(*cmd, stdin=json.dumps(rows))["reused"])
        self.assertTrue(self.step("finish", "--deliver", "table@1")["ready"])

    def test_declared_file_set_and_tampering(self):
        self.start("basic", "--delivery-dir", "delivery", "--expect", "table")
        self.sources()
        self.publish()
        self.evidence("table@1")
        self.assertIsNone(self.step("status", "--brief")["ready"])
        fields = ["--deliver", "table@1"]
        ready = self.step("status", "--brief", *fields)
        first = self.step("finish", "--check", *fields, expected=1)
        self.assertTrue(ready["content_ready"])
        self.assertEqual(first["gaps"], ready["gaps"])
        target = self.root / "delivery"
        self.assertFalse(target.exists())
        args = ["deliver", "--request-id", "one", "--ref", "table@1=reports/final.csv"]
        self.step("deliver", "--request-id", "one", "--ref", "table@1=../outside", expected=2)
        self.step(*args, "--ref", "table@1", expected=2)
        self.step(*args)
        self.assertTrue(self.step(*args)["reused"])
        self.step("deliver", "--request-id", "one", "--ref", "table@1=other", expected=2)
        self.step("finish", "--check", "--delivery", "one")
        self.step("finish", "--check", "--delivery", "one", *fields, *fields, expected=2)
        output = target / "reports/final.csv"
        self.assertEqual(output.read_bytes(), (self.work / "table.csv").read_bytes())
        output.write_text("altered")
        self.step("finish", "--delivery", "one", expected=1)
        self.step("deliver", "--request-id", "two", "--ref", "table@1", expected=2)
        self.assertEqual(output.read_text(), "altered")

    def interrupt(self, point, *args):
        script = Path(__file__).with_name("interrupt.py")
        entry = [*PYTHON, str(script), point, "--project", str(self.root)]
        self.step(*args, entry=entry, expected=79)

    def interrupt_delivery(self, point, destination="delivery"):
        self.start("basic", "--delivery-dir", destination)
        self.sources()
        self.publish()
        self.evidence("table@1")
        self.interrupt(point, "deliver", "--ref", "table@1", "--request-id", "copy")
        self.assertEqual(self.step("status")["pending_deliveries"], ["copy"])

    def test_interrupt_before_and_after_publication(self):
        for point in ("copy", "rename", "verify"):
            with self.subTest(point=point):
                self.interrupt_delivery(point, destination=point)
                self.assertEqual(self.step("resume")["deliveries"]["copy"]["status"], "signed")
                self.step("finish", "--delivery", "copy")
                delivered = self.root / point / "table.csv"
                self.assertEqual(delivered.read_bytes(), (self.work / "table.csv").read_bytes())

    def test_cancel_releases_interrupted_delivery_without_publishing(self):
        self.interrupt_delivery("copy")
        self.assertEqual(self.step("cancel", "stop")["status"], "cancelling")
        resumed = self.step("resume")
        receipt = resumed["deliveries"]["copy"]
        self.assertEqual(receipt["status"], "cancelled")
        self.assertFalse((self.root / "delivery").exists())
        self.assertFalse(Path(receipt["temporary"]).exists())
        retry = self.step("deliver", "--ref", "table@1", "--request-id", "copy", expected=1)
        self.assertEqual(retry["receipt"], receipt)
        self.assertEqual(self.step("cancel", "done")["status"], "cancelled")

    def test_recovery_releases_staging_when_delivery_sources_change(self):
        self.interrupt_delivery("rename")
        staging = Path(self.step("status", "--detail")["deliveries"]["copy"]["temporary"])
        self.assertTrue((staging / "table.csv").is_file())
        self.a.write_text("01,changed\n")
        receipt = self.step("resume")["deliveries"]["copy"]
        self.assertEqual(receipt["status"], "conflict")
        self.assertIn("changed file", receipt["reason"])
        self.assertFalse(staging.exists())
        self.assertFalse((self.root / "delivery").exists())

    def test_concurrent_same_request(self):
        self.start("basic", "--delivery-dir", "delivery")
        self.sources()
        self.publish()
        self.evidence("table@1")
        cmd = [*self.entry, "--work", self.work_id, "deliver", "--ref", "table@1", "--request-id", "one"]
        for result in self.race(cmd, cmd):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)["ready"])
        self.assertEqual(len(self.step("resume")["deliveries"]), 1)

    def test_strict_hash_once_per_stable_file(self):
        self.start("basic")
        self.step("add-input", "a", str(self.a), "--format", "csv")
        names = [f"f{i}" for i in range(13)]
        self.publish_batch(names)
        refs = [name + "@1" for name in names]
        self.evidence(*refs)
        deliver = [x for key in refs for x in ("--deliver", key)]
        for command in (["status"], ["finish", "--check", *deliver]):
            with patch.object(fingerprints, "fingerprint", wraps=fingerprints.fingerprint) as observe:
                self.step(*command)
                hashed = [call.args[0] for call in observe.call_args_list]
                self.assertCountEqual(hashed, [self.a, *(self.work / name for name in names)])
        stamp = self.a.stat()
        self.a.write_bytes(self.a.read_bytes().replace(b"A", b"X"))
        os.utime(self.a, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.step("finish", *deliver, expected=1)

    def test_path_escapes_and_replay(self):
        self.start("basic")
        self.sources()
        (self.work / "link").symlink_to(self.a)
        (self.work / "loop").symlink_to("loop")
        for path in ["link", "loop", str(self.a), "../../A.csv", str(self.config)]:
            self.step("publish", "x", path, "--format", "csv", expected=2)
        self.publish()
        self.step("publish", "y", "table.csv", "--format", "csv", expected=2)
        self.publish("table", ("table@1",), file="v2.csv", expected=2)
        self.step("decide", "x")
        self.step("--revision", "1", "block", "old", expected=2)

    def test_transition_interruption_on_both_sides_of_commit(self):
        for architecture in ("basic", "minimal"):
            for point in ("before", "after"):
                with self.subTest(architecture=architecture, point=point):
                    self.check_interrupted_transition(architecture, point)

    def check_interrupted_transition(self, architecture, point):
        self.start()
        self.step("coord", "note", "--text", "sealed")
        self.step("coord", "note", "--text", "result")
        move = [
            "--revision",
            "3",
            "transition",
            "--architecture",
            architecture,
            "--name",
            "publish",
            "--reason",
            "switch",
            "--request-id",
            "change",
        ]
        self.interrupt(point, *move)
        resumed = self.step("resume")
        self.assertEqual(resumed["current_stage"], "s1" if point == "before" else "s2")
        self.assertIn("evidence", resumed["stages"]["s1"]["uses"])
        if point == "before":
            self.assertNotIn("s2", resumed["stages"])
        elif architecture == "minimal":
            self.assertEqual(resumed["stages"]["s2"]["uses"], [])
        snapshots = {s["instance_id"] for s in resumed["stages"].values() if s["snapshot"]}
        self.assertEqual(snapshots, {d.name for d in (self.directory / "snapshots").iterdir()})
        result = self.step(*move)
        self.assertEqual(result["reused"], point == "after")
        self.assertEqual(result["revision"], 4)
        if architecture == "minimal":
            self.assertEqual(self.step("coord", "inspect")["coord"]["uses"], [])
            self.assertEqual(self.step("finish", "--check", expected=1)["gaps"], ["record a note first"])
        self.assertEqual(self.step("status", "--stage", "s1")["stage"]["sealed_revision"], 4)
        history = self.step("coord", "--stage", "s1", "inspect")["coord"]
        self.assertEqual(history["notes"], ["sealed", "result"])
        self.assertEqual(history["phase"], "sealed")
        self.step("coord", "--stage", "s1", "note", "--text", "edit", expected=2)
        self.assertEqual(self.step("team", "--stage", "s1")["revision"], 4)
        saved = json.loads((self.directory / "work.json").read_text())["requests"]["change"]
        self.assertEqual(saved["stage"], "s1")

    def test_competing_destinations_and_post_sign_check(self):
        self.start("basic", "--delivery-dir", "delivery", "--expect", "table")
        self.sources()
        self.publish()
        self.evidence("table@1")
        args = [*self.entry, "--work", self.work_id, "deliver", "--ref", "table@1", "--request-id"]
        jobs = self.race([*args, "alpha"], [*args, "beta"])
        self.assertEqual(sum(job.returncode == 0 for job in jobs), 1)
        receipts = self.step("status", "--detail")["deliveries"]
        self.assertEqual(len(receipts), 1)
        destination = self.root / "delivery"
        extra = destination / "unrelated"
        extra.write_text("unrelated")
        selected = ["--delivery", next(iter(receipts))]
        self.assertIn("unexpected", str(self.step("finish", "--check", *selected, expected=1)["gaps"]))
        extra.unlink()
        self.step("finish", *selected)
        brief = self.step("status", "--brief")
        signed = receipts[brief["delivery"]]
        self.assertEqual(brief["delivery_dir"], str(destination))
        self.assertEqual(brief["delivered_files"]["table@1"]["digest"], signed["files"]["table@1"]["digest"])
        self.assertEqual(brief["delivered_files"]["table@1"]["path"], "table.csv")
        self.assertEqual(brief["delivery_issues"], [])
        (destination / "table.csv").write_text("edited")
        self.assertTrue(self.step("status", "--brief")["delivery_issues"])
        public = self.step("status", "--detail")
        self.assertTrue(public["delivery_issues"])
        self.assertEqual(public["deliveries"], receipts)

    def test_unrelated_source_stays_current_and_single_request_replays(self):
        self.start("basic")
        cmd = ["add-input", "a", str(self.a), "--format", "csv/v1", "--request-id", "input"]
        registered = self.step(*cmd)
        self.assertEqual(self.step(*cmd)["artifact"], registered["artifact"])
        self.step("add-input", "b", str(self.b), "--format", "csv/v1")
        self.publish("A_part", ("a@1",))
        self.publish("B_part", ("b@1",))
        self.publish("both", ("A_part@1", "B_part@1"))
        self.evidence("both@1")
        self.b.write_text("02,B\n03,E\n")
        self.step("add-input", "b", str(self.b), "--format", "csv/v1")
        self.assertEqual(set(self.step("status", "--brief")["stale"]), {"B_part@1", "both@1"})
        self.publish("B_part", ("b@2",), file="b2.csv")
        self.publish("both", ("A_part@1", "B_part@2"), file="new.csv")
        self.step("finish", "--deliver", "both@2", expected=1)
        self.evidence("both@2")
        self.step("finish", "--deliver", "both@2")
