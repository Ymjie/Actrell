"""Exercise Python requests without parsing a CLI command for each action."""

from cli_fixture import ProjectCase

from trellis import Actor, ExecutionOptions, InvalidRequest, Project, Request, Runtime
from trellis.hosts import Host

DELEGATE = {"role": "member", "question": "Duplicate IDs?", "responsibility": "check orders"}


class RequestTests(ProjectCase):
    def setUp(self):
        super().setUp()
        self.start()
        project = Project(self.root)
        self.handle = Runtime(project).open(self.work_id, actor=Actor(Host("codex", project).environment))
        self.snapshot = self.directory / "work.json"

    def execute(self, request, request_id=None):
        return self.handle.execute(request, options=ExecutionOptions(request_id=request_id))

    def test_minimal_request_and_explicit_defaults(self):
        task = self.execute(Request("context"))
        self.assertIn("instructions", task)
        prepared = self.execute(Request("delegate", DELEGATE), request_id="q")
        explicit = dict(DELEGATE, input=[], constraint=[], outputs=[], exclude_session=[], supersede=[],
                        output_dir=None, task_key=None)
        repeated = self.execute(Request("delegate", explicit), request_id="q")
        self.assertTrue(repeated["reused"])
        self.assertEqual(repeated["assignment"], prepared["assignment"])
        self.assertEqual(repeated["revision"], task["revision"] + 1)

    def test_single_and_batch(self):
        one = {"name": "a", "path": "a", "format": "txt"}
        (self.work / "a").write_text("first")
        single = self.execute(Request("publish", one), request_id="one")
        self.assertEqual(single["artifact"]["ref"], "a@1")
        self.assertTrue(self.execute(Request("publish", dict(one, sources=[])), request_id="one")["reused"])
        rows = [dict(one, name=name, path=name) for name in ("b", "c")]
        for item in rows:
            (self.work / item["name"]).write_text(item["name"])
        batch = self.execute(Request("publish", {"rows": rows}), request_id="two")
        self.assertEqual([item["ref"] for item in batch["results"]], ["b@1", "c@1"])

    def test_field_errors_before_dispatch(self):
        row = {"name": "a", "path": "a", "format": "txt"}
        before = self.snapshot.read_bytes()
        for action, params, field, index in (
            ("context", {"brief": 0}, "brief", None),
            ("delegate", {"role": "member"}, "responsibility", None),
            ("delegate", dict(DELEGATE, actor="main"), "actor", None),
            ("delegate", dict(DELEGATE, input="a@1"), "input", None),
            ("publish", {"rows": []}, "rows", None),
            ("publish", dict(row, rows=[row]), "rows", None),
            ("publish", {"rows": [row, dict(row, path=3)]}, "path", 1),
        ):
            with self.subTest(params=params), self.assertRaises(InvalidRequest) as result:
                self.execute(Request(action, params), request_id="invalid" if action == "publish" else None)
            error = result.exception
            self.assertEqual((error.action, error.field, error.index), (action, field, index))
        with self.assertRaises(InvalidRequest) as result:
            self.execute(Request("publish", {"rows": [row]}))
        self.assertEqual(result.exception.field, "request_id")
        self.assertEqual(before, self.snapshot.read_bytes())

    def test_output_errors_identify_the_invalid_field_and_leave_no_receipt(self):
        first = {"name": "main", "format": "csv", "path": "main.csv"}
        before = self.snapshot.read_bytes()
        for second, location in (
            (None, "outputs[1]"),
            ({"name": "other", "format": "csv"}, "outputs[1].path"),
            (dict(first, format=3), "outputs[1].format"),
            (dict(first, extra=1), "outputs[1].extra"),
            (dict(first, name="other", path="../other"), "outputs[1].path"),
            (dict(first, name="MAIN", path="other"), "outputs[1].name"),
        ):
            params = dict(DELEGATE, output_dir="files", outputs=[first, second])
            with self.subTest(second=second), self.assertRaises(InvalidRequest) as caught:
                self.execute(Request("delegate", params), request_id="invalid")
            self.assertEqual((caught.exception.action, caught.exception.field), ("delegate", location))
        self.assertEqual(before, self.snapshot.read_bytes())
