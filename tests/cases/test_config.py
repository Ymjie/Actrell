import json
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from trellis import ExecutionOptions, InvalidRequest, InvalidState, Runtime

from . import counter
from .test_storage import MemoryStorage


class StorageConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / ".trellis/config.json"
        self.path = self.root / ".trellis/instances"

    def test_defaults_override_and_injection(self):
        config = Runtime(self.root).config["storage"]
        self.assertEqual(config, {"backend": "auto", "path": ".trellis/instances",
                                  "timeout_ms": 5000, "resolved_backend": "file"})
        self.assertFalse(self.config.parent.exists())
        self.config.parent.mkdir()
        self.config.write_text(json.dumps({"storage": {"backend": "sqlite", "path": "nested/db #1?",
                                                       "timeout_ms": 20}}))
        rt = Runtime(self.root, config={"storage": {"timeout_ms": 1}})
        self.assertEqual(rt.config["storage"]["timeout_ms"], 1)
        self.assertEqual(rt.instances(), [])
        self.assertFalse((self.root / "nested").exists())
        key = rt.activate("solo", {"outcome": "check"}).id
        self.assertTrue((self.root / "nested/db #1?").is_file())
        self.assertEqual(Runtime(self.root).open(key).id, key)
        with patch.dict(sys.modules, {"sqlite3": None, "fcntl": None}):
            injected = Runtime(self.root, storage=MemoryStorage())
            self.assertEqual(injected.config["storage"]["resolved_backend"], "injected")
            self.assertEqual(injected.instances(), [])

    def test_invalid_settings(self):
        self.config.parent.mkdir()
        for bad in ("[]", "null", "{", '{"storage":{},"storage":{}}', '{"unknown":1}',
                    '{"storage":{"timeout_ms":NaN}}'):
            with self.subTest(bad=bad), self.assertRaises(InvalidRequest):
                self.config.write_text(bad)
                Runtime(self.root)
        self.config.unlink()
        for bad in ([], {"backend": "other"}, {"path": " "}, {"timeout_ms": -1},
                    {"timeout_ms": True}, {"timeout": 42}):
            with self.subTest(bad=bad), self.assertRaises(InvalidRequest):
                Runtime(self.root, config={"storage": bad})

    def test_optional_dependencies_and_pinned_backend(self):
        with patch.dict(sys.modules, {"fcntl": None, "sqlite3": None}):
            rt = Runtime(self.root)
            self.assertTrue(rt.architectures())
            self.assertIn("sqlite3", rt.config["storage"]["error"])
            with self.assertRaisesRegex(InvalidState, "sqlite3"):
                rt.instances()
        with patch.dict(sys.modules, {"fcntl": None}):
            rt = Runtime(self.root)
            self.assertEqual(rt.config["storage"]["resolved_backend"], "sqlite")
            key = rt.activate("solo", {"outcome": "test"}).id
        self.assertEqual(Runtime(self.root).open(key).id, key)
        with self.assertRaisesRegex(InvalidState, "requires sqlite"):
            Runtime(self.root, config={"storage": {"backend": "file"}}).instances()
        other = self.root / "second"
        with patch.dict(sys.modules, {"sqlite3": None}):
            with self.assertRaisesRegex(InvalidState, "sqlite3"):
                Runtime(self.root).instances()
            Runtime(other).activate("solo", {"outcome": "test"})
        with patch.dict(sys.modules, {"fcntl": None}):
            with self.assertRaisesRegex(InvalidState, "fcntl"):
                Runtime(other).instances()
        with self.assertRaisesRegex(InvalidState, "requires file"):
            Runtime(other, config={"storage": {"backend": "sqlite"}}).instances()

    def test_sqlite_metadata_and_receipt_lookup(self):
        import sqlite3

        runtime = Runtime(self.root, config={"storage": {"backend": "sqlite"}})
        runtime.register(counter)
        instance = runtime.activate("counter")
        options = ExecutionOptions(request_id="one")
        instance.execute("increment", options=options)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
            db.execute("UPDATE receipts SET result = 'malformed'")
            db.commit()
        self.assertEqual(instance.state["value"], 1)
        self.assertEqual(instance.execute("increment", options=ExecutionOptions(request_id="two"))["result"], 2)
        with self.assertRaises(InvalidState):
            instance.execute("increment", options=options)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE instances SET state = 'malformed'")
            db.commit()
        self.assertEqual(runtime.instances()[0]["revision"], 3)
        with self.assertRaises(InvalidState):
            runtime.open(instance.id)

    def test_reject_unrelated_database(self):
        import sqlite3

        self.path.parent.mkdir()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE other (value)")
        original = self.path.read_bytes()
        with self.assertRaises(InvalidState):
            Runtime(self.root).activate("solo", {"outcome": "test"})
        self.assertEqual(self.path.read_bytes(), original)
