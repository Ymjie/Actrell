"""Exercise the same task through an injected host context and the member CLI."""

import json
from functools import partial
from pathlib import Path

from cli_fixture import ProjectCase
from trellis.cli.models import Architecture
from trellis.cli.project import Project
from trellis.hosts import Host


def output(name, path=None):
    return json.dumps({"name": name, "path": path or name + ".csv", "format": "csv/v1"})


class MemberTasks(ProjectCase):
    def injected(self, actor, **options):
        project = Project(self.root)
        key = self.members[actor][-1].split("=", 1)[1]
        return Host("codex", project).member_context(
            self.work_id, partial(Architecture, project=project), actor, key, **options
        )

    def test_fresh_members_finish_with_only_the_assigned_entrance(self):
        self.a.write_text("R7,10\nR7,12\n")
        self.b.write_text("41\n52\n41\n")
        for injected in (True, False):
            with self.subTest(injected=injected):
                name = "duplicates" if injected else "repeated"
                self.start("author", "--expect", name)
                self.sources()
                reader = self.delegate("--input", "a@1", question="Check the amounts for R7")
                writer = self.delegate("--input", "b@1", "--output-dir", "orders", "--output", output(name),
                                       question="Report repeated IDs once")
                calls = {reader: [], writer: []}

                def member_call(actor, *args):
                    calls[actor].append(args[0])
                    return self.step("--as", actor, *args)

                def take(actor):
                    if injected:
                        return self.injected(actor)
                    return member_call(actor, "context", "--wait-bound", "1")

                task = take(reader)
                self.assertIsNone(task["output_dir"])
                path, = task["inputs"].values()
                amounts = [line.split(",")[1] for line in Path(path).read_text().splitlines()]
                self.assertEqual(amounts, ["10", "12"])
                task = take(writer)
                path, = task["inputs"].values()
                ids = Path(path).read_text().splitlines()
                row, = task["publication"]["rows"]
                target = Path(task["output_dir"]) / row["path"]
                target.parent.mkdir(parents=True)
                target.write_text("\n".join(sorted({value for value in ids if ids.count(value) > 1})))
                self.assertEqual(target.read_text(), "41")
                if injected:
                    command = ["publish", row["name"], row["path"], "--format", row["format"], "--source", row["sources"][0]]
                else:
                    command, = task["publish_commands"]
                version = member_call(writer, *command)["artifact"]["ref"]
                self.assertEqual(version, name + "@1")
                self.assertEqual(calls[reader], [] if injected else ["context"])
                self.assertEqual(calls[writer], [*calls[reader], "publish"])

                for actor, message, refs in ((writer, f"41, {version}", ["--ref", version]),
                                             (reader, "R7: 10 and 12 differ", [])):
                    sender = ["--assignment", actor, "--session-id", "session-" + actor]
                    raw = self.step("receive", *sender, "--turn-id", "first", "--message", message)["reply"]
                    self.step("handoff", *sender, "--reply-id", raw["reply_id"], "--verdict", "accepted", *refs)
                    self.step("evidence", "merge", "--receipt", actor, "--basis", message)
                self.step("finish", "--deliver", version)
                resumed = self.call("--work", self.work_id, "resume", entry=self.entry)
                self.assertEqual(resumed["status"], "complete")
                self.assertEqual(set(resumed["accepted"]), {reader, writer})
                self.assertEqual(resumed["deliver"], [version])

    def test_read_only_and_file_tasks_share_the_scoped_context(self):
        self.start("author")
        self.sources()
        reader = self.delegate("--input", "a@1")
        writer = self.delegate("--input", "b@1", "--output-dir", "out", "--output", output("report", "sub/r.csv"))
        task = self.injected(reader)
        self.assertEqual(task, self.step("--as", reader, "context"))
        self.assertFalse(task["actions"])
        self.assertNotIn("publication", task)
        self.assertNotIn(str(self.b), str(task))
        task = self.injected(writer)
        cli = self.step("--as", writer, "context")
        command, = cli.pop("publish_commands")
        self.assertEqual(task, cli)
        self.assertEqual(task["publication"]["rows"], [
            {"name": "report", "path": "sub/r.csv", "format": "csv/v1", "sources": ["b@1"]}
        ])
        self.assertNotIn(str(self.a), str(task))
        path = Path(task["output_dir"]) / "sub/r.csv"
        path.parent.mkdir(parents=True)
        path.write_bytes(self.b.read_bytes())
        self.assertEqual(self.step("--as", writer, *command)["artifact"]["ref"], "report@1")
        self.assertNotIn("publication", self.injected(writer))

    def test_one_atomic_batch_with_per_output_sources_and_retry(self):
        self.start("author")
        self.sources()
        actor = self.delegate("--input", "a@1", "--input", "b@1", "--output-dir", "out",
                              "--output", output("first"), "--output", output("second"))
        task = self.step("--as", actor, "context")
        self.assertEqual(task["publication"], self.injected(actor)["publication"])
        command, = task["publish_commands"]
        rows = task["publication"]["rows"]
        self.assertEqual(task["missing"]["publish"], ["source"])
        self.assertEqual(task["source_choices"], ["a@1", "b@1"])
        root = Path(task["output_dir"])
        root.mkdir()
        for i, row in enumerate(rows):
            self.assertFalse(row["sources"])
            row["sources"] = [task["source_choices"][i]]
            (root / row["path"]).write_text(row["name"])
        rows[1]["sources"] = ["unknown@1"]
        self.step("--as", actor, *command, stdin=json.dumps(rows), expected=2)
        self.assertFalse(self.injected(actor)["produced"])
        rows[1]["sources"] = ["b@1"]
        result = self.step("--as", actor, *command, stdin=json.dumps(rows))
        self.assertEqual([item["ref"] for item in result["results"]], ["first@1", "second@1"])
        self.assertTrue(self.step("--as", actor, *command, stdin=json.dumps(rows))["reused"])
        self.assertNotIn("publication", self.injected(actor))

    def test_refresh_replaces_the_source_and_uses_a_fresh_path(self):
        self.start()
        self.sources()
        writer = self.delegate("--input", "a@1", "--output-dir", "out", "--output", output("report"))
        self.publish("report", ("a@1",), actor=writer)
        self.a.write_text("changed")
        self.assertNotIn("publication", self.injected(writer))
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.step("coord", "grant", "--assignment", writer, "--input", "a@2")
        task = self.step("--as", writer, "context")
        row, = task["publication"]["rows"]
        self.assertEqual(row["sources"], ["a@2"])
        self.assertNotEqual(row["path"], "report.csv")
        (Path(task["output_dir"]) / row["path"]).write_text("new")
        result = self.step("--as", writer, *task["publish_commands"][0])
        self.assertEqual(result["artifact"]["ref"], "report@2")
        self.assertNotIn("publication", self.injected(writer))

    def test_delta_detects_file_changes_without_committing_or_leaking_peer_information(self):
        self.start()
        self.sources()
        actor = self.delegate("--input", "a@1", "--output-dir", "out", "--output", output("report"))
        previous = self.step("--as", actor, "context")
        peer = self.delegate("--input", "b@1")
        cmd = ["--as", actor, "context", "--brief", "--since", "-"]
        first = self.step(*cmd, stdin=json.dumps(previous))
        self.assertFalse(first["changes"])
        self.assertNotIn(peer, str(first))
        self.step(*cmd, stdin=json.dumps(self.injected(peer)), expected=2)
        snapshot = self.directory / "work.json"
        before = snapshot.read_bytes()
        self.a.write_text("new")
        delta = self.step(*cmd, stdin=json.dumps(previous))
        self.assertEqual(delta["revision"], first["revision"])
        self.assertEqual(delta["changes"]["stale_inputs"], ["a@1"])
        self.assertNotIn("publish", delta["changes"]["actions"])
        self.assertIn("publish_commands", delta["removed"])
        self.assertIn("publication", delta["removed"])
        self.assertEqual(before, snapshot.read_bytes())
        stale = self.injected(actor)
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.step("coord", "grant", "--assignment", actor, "--input", "a@2")
        update = self.injected(actor, previous=stale, brief=True)
        self.assertEqual(update["changes"]["inputs"], {"a@2": str(self.a)})
        self.assertIn("stale_inputs", update["removed"])
        self.assertEqual(update["changes"]["publication"]["rows"][0]["sources"], ["a@2"])

    def test_two_stage_review_uses_the_same_session(self):
        self.configure(settings={"flow": {"phased_review": True}})
        self.start()
        self.sources()
        self.publish("draft", ("a@1",))
        actor = self.delegate("--input", "a@1")
        first = self.injected(actor)
        self.assertFalse(first["actions"])
        self.assertNotIn("draft@1", str(first))
        grant = ["coord", "grant", "--assignment", actor, "--input", "draft@1"]
        vote = ["--as", actor, "coord", "vote", "--choice", "approve"]
        self.step(*grant, expected=2)
        self.step(*vote, expected=2)
        self.step("receive", "--assignment", actor, "--session-id", "session-" + actor,
                  "--turn-id", "initial", "--message", "one match")
        waiting = self.step("--as", actor, "context")
        self.assertIn("wait", waiting["guidance"])
        self.assertNotIn("draft@1", str(waiting))
        self.step(*grant)
        changes = self.injected(actor, previous=waiting)["changes"]
        self.assertIn("draft@1", changes["inputs"])
        self.assertEqual(changes["actions"], ["coord:vote"])
        self.assertIn("steps", changes["guidance"])
        self.step(*vote)
        self.assertEqual(self.step("coord", "inspect")["coord"]["votes"], {actor: "approve"})

    def test_child_versions_become_choices_only_after_handoff(self):
        self.configure(settings={"flow": {"member_delegation": True}})
        self.start()
        self.sources()
        parent = self.delegate("--input", "a@1", "--output-dir", "writer", "--output", output("report"))
        child = self.delegate("--input", "a@1", "--output-dir", "part", parent=parent)
        self.publish("draft", ("a@1",), actor=child)
        before = self.injected(parent)
        self.assertEqual(before["publication"]["rows"][0]["sources"], ["a@1"])
        self.assertNotIn("draft@1", str(before))
        self.handoff(child, "draft@1", parent=parent)
        task = self.step("--as", parent, "context")
        self.assertEqual(task["source_choices"], ["a@1", "draft@1"])
        self.assertFalse(task["publication"]["rows"][0]["sources"])
        command, = task["publish_commands"]
        (Path(task["output_dir"]) / "report.csv").write_text("final")
        self.step("--as", parent, *command, expected=2)
        result = self.step("--as", parent, *command, "--source", "draft@1")
        self.assertEqual(result["artifact"]["sources"], ["draft@1"])
