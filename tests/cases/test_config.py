import json
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime

from . import counter
from .test_storage import MemoryStorage


class StorageConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / ".actrell/config.json"
        self.path = self.root / ".actrell/instances"

    def test_defaults_override_and_injection(self):
        config = Runtime(self.root).config["storage"]
        self.assertEqual(config, {"backend": "auto", "path": ".actrell/instances",
                                  "timeout_ms": 5000, "resolved_backend": "file"})
        self.assertFalse(self.config.parent.exists())
        self.config.parent.mkdir()
        self.config.write_text(json.dumps({"storage": {"backend": "sqlite", "path": "nested/db #1%",
                                                       "timeout_ms": 20}}))
        rt = Runtime(self.root, config={"storage": {"timeout_ms": 1}})
        self.assertEqual(rt.config["storage"]["timeout_ms"], 1)
        self.assertEqual(rt.instances(), [])
        self.assertFalse((self.root / "nested").exists())
        key = rt.activate("goal-acceptance", {"outcome": "check"}).id
        self.assertTrue((self.root / "nested/db #1%").is_file())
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
            key = rt.activate("goal-acceptance", {"outcome": "test"}).id
        self.assertEqual(Runtime(self.root).open(key).id, key)
        with self.assertRaisesRegex(InvalidState, "requires sqlite"):
            Runtime(self.root, config={"storage": {"backend": "file"}}).instances()
        other = self.root / "second"
        with patch.dict(sys.modules, {"sqlite3": None}):
            with self.assertRaisesRegex(InvalidState, "sqlite3"):
                Runtime(self.root).instances()
            Runtime(other).activate("goal-acceptance", {"outcome": "test"})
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
        instance.propose({"objective": "count"}, options=options)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA application_id").fetchone(), (int.from_bytes(b"ACT2", "big"),))
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
            db.execute("UPDATE receipts SET result = 'malformed'")
            db.commit()
        self.assertEqual(len(instance.context()["active"]), 1)
        self.assertEqual(instance.propose({"objective": "count"}, options=ExecutionOptions(request_id="two"))["work_id"], "W2")
        with self.assertRaises(InvalidState):
            instance.propose({"objective": "count"}, options=options)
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
            Runtime(self.root).activate("goal-acceptance", {"outcome": "test"})
        self.assertEqual(self.path.read_bytes(), original)


class ArchitectureConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        mock_home = patch.object(Path, "home", side_effect=AssertionError("unexpected home directory lookup"))
        mock_home.start()
        self.addCleanup(mock_home.stop)

    def test_only_enabled_builtins_are_imported(self):
        with patch.dict(sys.modules, {"actrell.architectures.builtins.quorum_vote": None}):
            runtime = Runtime(self.root, config={"architectures": {"builtins": ["goal-acceptance"]}})
            self.assertEqual([item["name"] for item in runtime.architectures()], ["goal-acceptance"])

    def test_project_defaults_and_discovery(self):
        config = self.root / ".actrell/config.json"
        config.parent.mkdir()
        config.write_text(json.dumps({"architectures": {
            "builtins": ["quorum-vote", "goal-acceptance"],
            "defaults": {"quorum-vote": {"choices": ["a", "b"], "quorum": 2}, "counter": {"value": 42}},
        }}))
        runtime = Runtime(self.root, config={"architectures": {
            "builtins": ["quorum-vote"], "defaults": {"quorum-vote": {"quorum": 3}},
        }})
        self.assertEqual([a["name"] for a in runtime.architectures()], ["quorum-vote"])
        with self.assertRaises(InvalidRequest):
            runtime.activate("goal-acceptance", {"outcome": "disabled"})
        spec = runtime.describe("quorum-vote")["inputs"]
        self.assertFalse(spec["choices"]["required"])
        self.assertEqual(spec["quorum"]["default"], 3)
        spec["choices"]["default"].clear()
        runtime.config["architectures"]["defaults"]["quorum-vote"]["choices"].clear()
        poll = runtime.activate("quorum-vote")
        self.assertEqual(poll.state["choices"], ["a", "b"])
        self.assertEqual(poll.context()["context"]["quorum"], 3)
        self.assertEqual(runtime.activate("quorum-vote", {"quorum": 1}).context()["context"]["quorum"], 1)
        self.assertEqual(Runtime(self.root).activate("quorum-vote").context()["context"]["quorum"], 2)
        self.assertEqual(Runtime(self.root).open(poll.id).context()["context"]["quorum"], 3)
        runtime.register(counter)
        self.assertEqual(runtime.activate("counter").state["value"], 42)

    def test_invalid_architecture_config(self):
        for settings in ({"bad": True}, {"builtins": "quorum-vote"}, {"builtins": ["goal-acceptance", "goal-acceptance"]},
                         {"builtins": ["other"]}, {"modules": ["../x"]}, {"modules": ["x", "x"]},
                         {"modules": [True]}, {"defaults": []}, {"defaults": {"": {}}},
                         {"defaults": {"quorum-vote": {"quorum": True}}}, {"defaults": {"quorum-vote": {"wrong": 1}}}):
            with self.subTest(settings=settings), self.assertRaises(InvalidRequest):
                Runtime(self.root, config={"architectures": settings})

    def test_isolated_project_packages(self):
        runtimes = []
        for index in (1, 2):
            project = self.root / str(index)
            package = project / "custom"
            package.mkdir(parents=True)
            (package / "__init__.py").write_text("")
            (package / "helper.py").write_text(f"START = {index}")
            module = Path(counter.__file__).read_text().replace("value: int = 0", "value: int = START")
            (package / "counter.py").write_text("from .helper import START\n" + module)
            settings = {"architectures": {"builtins": [], "modules": ["custom.counter"]}}
            runtime = Runtime(project, config=settings)
            self.assertEqual(runtime.describe("counter")["inputs"]["value"]["default"], index)
            runtimes.append(runtime)
        for index, runtime in enumerate(runtimes, 1):
            work = runtime.activate("counter")
            self.assertEqual(Runtime(runtime.root, config=settings).open(work.id).state["value"], index)

    def test_configured_modules_follow_project_config(self):
        config = self.root / ".actrell/config.json"
        config.parent.mkdir()
        (self.root / "counter.py").write_text(Path(counter.__file__).read_text())
        for modules in ([], ["counter"], []):
            settings = {"builtins": [], "modules": modules}
            config.write_text(json.dumps({"architectures": settings}))
            runtime = Runtime(self.root)
            self.assertEqual([m["name"] for m in runtime.architectures()], modules)
            self.assertEqual(runtime.config["architectures"], {**settings, "defaults": {}})
