"""A failed commit cannot publish a snapshot or a new document revision."""

import json

from cli_fixture import ProjectCase

from trellis import Actor, ExecutionOptions, InvalidState, Project, Request, Runtime
from trellis.binding import Store
from trellis.hosts import Host
from trellis.kernel import ConcurrentChange, RequestConflict, RevisionConflict


class KernelTests(ProjectCase):
    def setUp(self):
        super().setUp()
        self.start("solo")
        project = Project(self.root)
        self.host = Host("codex", project).environment
        self.store = Store(self.host, self.work_id)
        self.work = Runtime(project).open(self.work_id, actor=Actor(self.host))

    def test_flat_document_and_optimistic_commit(self):
        stale = self.store.load()
        self.assertEqual(stale.data["schema_version"], 7)
        self.assertEqual(stale.data["outcome"], "merge")
        self.assertNotIn("extensions", stale.data)
        self.assertNotIn("uses", stale.stage)
        self.assertNotIn("required_uses", stale.stage)
        request = Request("decide", {"reason": "approved"})
        options = ExecutionOptions(request_id="once", expected_revision=1)
        self.assertEqual(self.work.execute(request, options=options)["revision"], 2)
        before = self.store.path.read_bytes()
        self.assertTrue(self.work.execute(request, options=options)["reused"])
        with self.assertRaises(RequestConflict):
            self.work.execute(Request("decide", {"reason": "changed"}), options=options)
        with self.assertRaises(RevisionConflict):
            self.work.execute(request, options=ExecutionOptions(expected_revision=1))
        stale.changed("obsolete")
        with self.assertRaises(ConcurrentChange):
            self.store.commit(stale)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_invalid_snapshot_references_are_rejected_before_evaluation(self):
        data = self.store.read()
        for name in ("../../work.json", "r2.json", "", 1):
            with self.subTest(snapshot=name):
                data["stages"]["s1"]["snapshot"] = name
                before = json.dumps(data)
                self.store.path.write_text(before)
                with self.assertRaisesRegex(InvalidState, "invalid snapshot reference"):
                    self.work.execute(Request("decide", {"reason": "invalid"}))
                self.assertEqual(self.store.path.read_text(), before)
