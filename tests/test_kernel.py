"""A failed commit cannot publish a snapshot or a new document revision."""

import json

from cli_fixture import ProjectCase

from trellis import Project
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

    def test_old_work_format_fails_without_writing(self):
        data = self.store.read()
        data["schema_version"] = 7
        before = json.dumps(data)
        self.store.path.write_text(before)
        with self.assertRaisesRegex(ValueError, "found schema_version 7"):
            self.store.load()
        self.assertEqual(self.store.path.read_text(), before)

    def test_invalid_snapshot_fails_before_loading_an_architecture(self):
        data = self.store.read()
        for field, value in [("main_history", []), ("main_history", [None]), ("host_features", "offline"),
                             ("recovery_actions", None), ("outcome", "")]:
            with self.subTest(field=field, value=value):
                self.store.path.write_text(json.dumps({**data, field: value}))
                self.step("context", expected=2)
