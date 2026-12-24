"""A failed commit cannot publish a snapshot or a new document revision."""

import json

from cli_fixture import ProjectCase

from trellis import InvalidState, Project
from trellis.binding import Store
from trellis.hosts import Host
from trellis.kernel import WORK_SCHEMA, ConcurrentChange


class KernelTests(ProjectCase):
    def setUp(self):
        super().setUp()
        self.start("shared-work")
        self.store = Store(Host("codex", Project(self.root)).environment, self.work_id)

    def test_stale_draft_cannot_overwrite_the_committed_snapshot(self):
        stale = self.store.load()
        self.assertEqual(stale.data["schema_version"], WORK_SCHEMA)
        self.assertEqual(stale.data["outcome"], "merge")
        committed = self.step("note", "--text", "approved")
        before = self.store.path.read_bytes()
        stale.record("note", {"text": "stale"})
        with self.assertRaises(ConcurrentChange):
            self.store.commit(stale)
        self.assertEqual(self.store.path.read_bytes(), before)
        board = self.step("board")
        self.assertEqual(board["revision"], committed["revision"])
        self.assertEqual(board["result"]["events"], [committed["result"]])

    def test_invalid_snapshot_references_are_rejected_before_evaluation(self):
        data = self.store.read()
        for name in ("../../work.json", "r2.json", "", 1):
            with self.subTest(snapshot=name):
                data["stages"]["s1"]["snapshot"] = name
                before = json.dumps(data)
                self.store.path.write_text(before)
                with self.assertRaisesRegex(InvalidState, "invalid snapshot reference"):
                    self.store.load()
                self.assertEqual(self.store.path.read_text(), before)
