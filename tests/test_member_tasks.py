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
