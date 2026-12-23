import json
import os
import subprocess
import sys
from pathlib import Path

from cli_fixture import PACKAGE, ProjectCase


class Transactions(ProjectCase):
    def test_signs_batches_while_member_is_bound_and_checks_every_receipt_on_close(self):
        self.start("shared-work", "--delivery-dir", "delivery", "--expect", "first", "--expect", "last")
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
        self.start("solo", "--expect", "Report")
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
        self.start("solo", "--expect", "table")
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
        self.start("solo", "--delivery-dir", "delivery", "--expect", "table")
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

    def test_interrupt_before_and_after_publication(self):
        for point in ("copy", "rename", "signed"):
            self.start("solo", "--delivery-dir", point)
            self.sources()
            self.publish()
            self.evidence("table@1")
            original = self.entry
            code = """import os,sys
sys.path.insert(0,sys.argv.pop(1))
from trellis.cli import main
from trellis.core import delivery
point=sys.argv.pop(1)
if point=='copy':
    delivery.shutil.copyfileobj=lambda *a:os._exit(79)
elif point=='rename':
    delivery.publish_directory=lambda *a:os._exit(79)
else:
    delivery.verify=lambda *a:os._exit(79)
sys.exit(main(sys.argv[1:],host_name='codex'))"""
            self.entry = [sys.executable, "-IBS", "-c", code, str(PACKAGE.parent), point, *original[3:]]
            self.step("deliver", "--ref", "table@1", "--request-id", "copy", expected=79)
            self.entry = original
            self.assertEqual(self.step("status")["pending_deliveries"], ["copy"])
            self.assertEqual(self.step("resume")["deliveries"]["copy"]["status"], "signed")
            self.step("finish", "--delivery", "copy")

    def test_cancel_releases_interrupted_delivery_without_publishing(self):
        self.start("solo", "--delivery-dir", "delivery")
        self.sources()
        self.publish()
        self.evidence("table@1")
        original = self.entry
        code = """import os,sys
sys.path.insert(0,sys.argv.pop(1))
from trellis.cli import main
from trellis.core import delivery
delivery.shutil.copyfileobj=lambda *a:os._exit(79)
sys.exit(main(sys.argv[1:],host_name='codex'))"""
        self.entry = [sys.executable, "-IBS", "-c", code, str(PACKAGE.parent), *original[3:]]
        self.step("deliver", "--ref", "table@1", "--request-id", "copy", expected=79)
        self.entry = original
        self.assertEqual(self.step("status")["pending_deliveries"], ["copy"])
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
        self.start("solo", "--delivery-dir", "delivery")
        self.sources()
        self.publish()
        self.evidence("table@1")
        code = """import os,sys
sys.path.insert(0,sys.argv.pop(1))
from trellis.cli import main
from trellis.core import delivery
delivery.publish_directory=lambda *a:os._exit(79)
sys.exit(main(sys.argv[1:],host_name='codex'))"""
        interrupted = [sys.executable, "-IBS", "-c", code, str(PACKAGE.parent), *self.entry[3:]]
        self.call(
            "--work", self.gid, "deliver", "--ref", "table@1", "--request-id", "old", expected=79, entry=interrupted
        )
        staging = Path(self.step("status", "--detail")["deliveries"]["old"]["temporary"])
        self.assertTrue((staging / "table.csv").is_file())
        self.a.write_text("01,changed\n")
        receipt = self.step("resume")["deliveries"]["old"]
        self.assertEqual(receipt["status"], "conflict")
        self.assertIn("update changed original inputs", receipt["reason"])
        self.assertFalse(staging.exists())
        self.assertFalse((self.root / "delivery").exists())

    def test_concurrent_same_request(self):
        self.start("solo", "--delivery-dir", "delivery")
        self.sources()
        self.publish()
        self.evidence("table@1")
        cmd = [*self.entry, "--work", self.gid, "deliver", "--ref", "table@1", "--request-id", "one"]
        procs = [
            subprocess.Popen(cmd, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)
        ]
        for proc in procs:
            out, err = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 0, err)
            self.assertTrue(json.loads(out)["ready"])
        self.assertEqual(len(self.step("resume")["deliveries"]), 1)

    def test_strict_hash_once_per_stable_file(self):
        self.start("solo")
        self.step("add-input", "a", str(self.a), "--format", "csv")
        batch = []
        for i in range(13):
            name = f"f{i}"
            (self.work / name).write_text(name)
            batch.append({"name": name, "path": name, "format": "text", "sources": ["a@1"]})
        self.step("publish", "--batch", "-", "--request-id", "many", stdin=json.dumps(batch))
        refs = [r["name"] + "@1" for r in batch]
        self.evidence(*refs)
        code = """import sys
sys.path.insert(0,sys.argv.pop(1))
from trellis.cli import main
from trellis.core import storage
from unittest.mock import patch
with patch.object(storage,'fingerprint', wraps=storage.fingerprint) as observe:
    code=main(sys.argv[1:],host_name='codex')
    assert observe.call_count==14,observe.call_count
    raise SystemExit(code)"""
        old = self.entry
        self.entry = [sys.executable, "-IBS", "-c", code, str(PACKAGE.parent), *old[3:]]
        self.step("status")
        deliver = [x for key in refs for x in ("--deliver", key)]
        self.step("finish", "--check", *deliver)
        self.entry = old
        stamp = self.a.stat()
        self.a.write_bytes(self.a.read_bytes().replace(b"A", b"X"))
        os.utime(self.a, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.step("finish", *deliver, expected=1)

    def test_path_escapes_and_replay(self):
        self.start("solo")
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
        original = self.entry
        code = """import os,sys
sys.path.insert(0,sys.argv.pop(1))
from trellis.cli import main
from trellis.core import state
point=sys.argv.pop(1)
write=state.write_json
def interrupt(path,value):
    if path.name=='work.json' and point=='before':
        os._exit(77)
    write(path,value)
    if path.name=='work.json' and point=='after':
        os._exit(77)
state.write_json=interrupt
sys.exit(main(sys.argv[1:],host_name='codex'))"""
        for point in ("before", "after"):
            self.start()
            self.step("work", "note", "sealed")
            note = self.step("coord", "facts", "add", "result", "--json")
            move = [
                "--revision",
                "3",
                "transition",
                "--architecture",
                "solo",
                "--name",
                "publish",
                "--reason",
                "switch",
                "--request-id",
                "change",
            ]
            self.entry = [sys.executable, "-IBS", "-c", code, str(PACKAGE.parent), point, *original[3:]]
            self.step(*move, expected=77)
            self.entry = original
            resumed = self.step("resume")
            self.assertEqual(resumed["current_stage"], "s1" if point == "before" else "s2")
            active = set(s["instance_id"] for s in resumed["stages"].values())
            self.assertEqual(active, {d.name for d in (self.directory / "architecture").iterdir()})
            result = self.step(*move)
            self.assertEqual(result["reused"], point == "after")
            self.assertEqual(result["revision"], 4)
            self.assertEqual(self.step("status", "--stage", "s1")["stage"]["sealed_revision"], 4)
            self.assertEqual(self.step("work", "--stage", "s1", "list")["work"]["events"][0]["text"], "sealed")
            self.assertEqual(self.step("coord", "--stage", "s1", "facts", "list", "--json"), [note])
            self.step("work", "--stage", "s1", "note", "edit", expected=2)
            self.step("coord", "--stage", "s1", "facts", "add", "edit", expected=2)
            self.assertEqual(self.step("team", "--stage", "s1")["revision"], 4)
            saved = json.loads((self.directory / "work.json").read_text())["requests"]["change"]
            self.assertEqual(saved["stage"], "s1")

    def test_competing_destinations_and_post_sign_check(self):
        self.start("solo", "--delivery-dir", "delivery", "--expect", "table")
        self.sources()
        self.publish()
        self.evidence("table@1")
        args = [*self.entry, "--work", self.gid, "deliver", "--ref", "table@1", "--request-id"]
        jobs = [
            subprocess.Popen(args + [key], cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for key in ["alpha", "beta"]
        ]
        for job in jobs:
            job.communicate(timeout=10)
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
        self.start("solo")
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
