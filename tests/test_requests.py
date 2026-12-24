"""Exercise Python requests without parsing a CLI command for each action."""

from functools import partial

from cli_fixture import ProjectCase
from trellis.catalog import Architecture, Project
from trellis.capabilities.contract import Request
from trellis.kernel.errors import InvalidRequest
from trellis.capabilities.assembly.executor import execute
from trellis.capabilities.assembly.state import Store
from trellis.hosts import Host


DELEGATE = {"role": "member", "question": "Duplicate IDs?", "responsibility": "check orders"}


class RequestTests(ProjectCase):
    def setUp(self):
        super().setUp()
        self.start()
        project = Project(self.root)
        self.store = Store(Host("codex", project).environment, self.work_id, partial(Architecture, project=project))

    def test_minimal_request_and_explicit_defaults(self):
        task = execute(self.store, Request("context"))
        self.assertIn("instructions", task)
        prepared = execute(self.store, Request("delegate", DELEGATE), request_id="q")
        explicit = dict(DELEGATE, input=[], constraint=[], outputs=[], exclude_session=[], supersede=[],
                        output_dir=None, task_key=None)
        repeated = execute(self.store, Request("delegate", explicit), request_id="q")
        self.assertTrue(repeated["reused"])
        self.assertEqual(repeated["assignment"], prepared["assignment"])
        self.assertEqual(repeated["revision"], task["revision"] + 1)

    def test_single_and_batch(self):
        one = {"name": "a", "path": "a", "format": "txt"}
        (self.work / "a").write_text("first")
        single = execute(self.store, Request("publish", one), request_id="one")
        self.assertEqual(single["artifact"]["ref"], "a@1")
        self.assertTrue(execute(self.store, Request("publish", dict(one, sources=[])), request_id="one")["reused"])
        rows = [dict(one, name=name, path=name) for name in ("b", "c")]
        for item in rows:
            (self.work / item["name"]).write_text(item["name"])
        batch = execute(self.store, Request("publish", {"rows": rows}), request_id="two")
        self.assertEqual([item["ref"] for item in batch["results"]], ["b@1", "c@1"])

    def test_field_errors_before_dispatch(self):
        row = {"name": "a", "path": "a", "format": "txt"}
        before = self.store.read()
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
                execute(self.store, Request(action, params), request_id="invalid" if action == "publish" else None)
            error = result.exception
            self.assertEqual((error.action, error.field, error.index), (action, field, index))
        with self.assertRaises(InvalidRequest) as result:
            execute(self.store, Request("publish", {"rows": [row]}))
        self.assertEqual(result.exception.field, "request_id")
        self.assertEqual(before, self.store.read())

    def test_output_errors_identify_the_invalid_field_and_leave_no_receipt(self):
        first = {"name": "main", "format": "csv", "path": "main.csv"}
        before = self.store.read()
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
                execute(self.store, Request("delegate", params), request_id="invalid")
            self.assertEqual((caught.exception.action, caught.exception.field), ("delegate", location))
        self.assertEqual(before, self.store.read())

    def test_dynamic_contract_and_resume_replay(self):
        for request in (
            Request("coord:vote"), Request("coord:vote", {"choice": 42}),
            Request("coord:grant", {"assignment": "a", "input": []}),
            Request("coord:grant", {"assignment": "a", "input": ["file@1"], "record": 1}),
            Request("receive", {"source": "host"}), Request("grant-inputs"),
            Request("resume", {"no_live_sessions": True, "live_session": ["a"]}),
        ):
            with self.subTest(request=request), self.assertRaises(InvalidRequest):
                execute(self.store, request)
        for action in ("team", "artifacts", "context", "coord:inspect", "native:get"):
            with self.assertRaises(InvalidRequest):
                execute(self.store, Request(action), request_id="vote")
        execute(self.store, Request("coord:vote", {"choice": "B"}), request_id="vote")
        state = execute(self.store, Request("coord:inspect"))["coord"]
        self.assertEqual(state["votes"], {"main": "B"})
        first = execute(self.store, Request("resume"), request_id="resume")
        again = execute(self.store, Request("resume", {"live_session": []}), request_id="resume")
        self.assertTrue(again["reused"])
        self.assertEqual(again["committed_revision"], first["revision"])
