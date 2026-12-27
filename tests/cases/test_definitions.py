import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from actrell import DeclarationError, ExecutionOptions, InvalidRequest, InvalidState, Runtime
from actrell.catalog.definitions import Definitions

from . import IsolatedHome, review_fixture


class Compilations(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.runtime = Runtime(self.project)
        self.source = self.library / "plan"
        self.source.mkdir(parents=True)
        (self.source / "ARCHITECTURE.md").write_text("按目标自主完成")
        self.version = self.runtime.architectures("plan")["version"]
        self.data = {"goal": "自主完成", "rules": ["自主"],
                     "inputs": {"objective": {"type": "string"}}, "settings": {"draft": True}}
        self.params = {"objective": "咖啡店"}

    def start(self, runtime, *args, **kwargs):
        created = runtime.start(*args, **kwargs)
        return runtime.open(created["instance_id"])

    def compile(self, **options):
        return self.runtime.compile("plan", definition=self.data, version=self.version, **options)

    def test_compile_is_independent_immutable_and_deduplicated(self):
        preview = self.compile(check=True)
        key = preview["definition_id"]
        self.assertFalse((self.home / "definitions").exists())
        self.assertEqual(self.runtime.compile("plan")["candidates"], [])
        with ThreadPoolExecutor(5) as pool:
            results = list(pool.map(lambda i: self.compile(model=f"model{i}"), range(8)))
        self.assertEqual({r["definition_id"] for r in results}, {key})
        self.assertEqual(sum(r["created"] for r in results), 1)
        store = Definitions(self.home, self.runtime.catalog.resolve("plan"))
        self.assertEqual(len(store.history(key)), 8)
        self.assertEqual(self.runtime.compile("plan")["candidates"][0]["compilations"], 8)
        self.assertEqual(self.runtime.instances(), [])
        self.assertFalse((self.project / ".actrell").exists())
        self.assertIsNone(self.runtime.architectures("plan")["definition_id"])
        self.data["workflow"] = []
        with self.assertRaises(InvalidRequest):
            self.compile()

    def test_invalid_candidate_does_not_start_from_original(self):
        for check in (False, True):
            with self.assertRaises(InvalidRequest) as rejected:
                self.runtime.start("plan", self.params, definition_id="invalid", version=self.version, check=check)
            self.assertEqual(rejected.exception.code, "definition.missing")
        self.assertEqual(self.runtime.instances(), [])
        self.assertEqual(self.runtime.definitions("plan")["candidates"], [])

    def test_damaged_candidate_is_isolated_from_selected_and_new_compilations(self):
        current = review_fixture(self.runtime, "plan", self.data)
        self.runtime.definitions("plan", select=current)
        self.data["goal"] = "其他候选"
        key = self.compile()["definition_id"]
        store = self.runtime.catalog.store("plan")
        (store.objects / (key + ".json")).write_text("{")
        info = self.runtime.architectures("plan")
        self.assertEqual(info["definition_id"], current)
        self.assertEqual(info["diagnostics"][0]["definition_id"], key)
        self.assertEqual(self.start(self.runtime, "plan", self.params).read()["definition_id"], current)
        with self.assertRaises(InvalidState):
            self.start(self.runtime, "plan", self.params, definition_id=key)
        self.data["goal"] = "新候选"
        self.assertTrue(self.compile()["created"])

    def test_untrusted_compilation(self):
        (self.source / "architecture.py").write_text("raise AssertionError()")
        self.version = self.runtime.architectures("plan")["version"]
        self.assertEqual(self.compile(check=True)["trust_status"], "required")
        with self.assertRaises(InvalidRequest) as denied:
            self.compile()
        self.assertEqual(denied.exception.code, "architecture.trust_required")
        (self.source / "architecture.py").write_text("def broken(:")
        self.version = self.runtime.architectures("plan")["version"]
        with self.assertRaises(DeclarationError):
            self.compile(check=True)
        self.assertFalse((self.home / "definitions").exists())

    def test_concurrent_first_use_and_independent_projects(self):
        choices = [review_fixture(self.runtime, "plan", dict(self.data, goal=title)) for title in ("A", "B", "C")]

        def start(key):
            try:
                self.runtime.definitions("plan", select=key, expected_revision=0)
                return self.start(self.runtime, "plan", self.params, version=self.version).id
            except InvalidRequest as error:
                self.assertEqual(error.code, "definition.conflict")
                return None

        with ThreadPoolExecutor(3) as pool:
            ids = list(pool.map(start, choices))
        self.assertEqual(sum(bool(i) for i in ids), 1)
        items = self.runtime.definitions("plan")
        chosen = items["selected"]
        self.assertEqual(len(items["candidates"]), 3)
        self.assertEqual(items["revision"], 1)
        other = Runtime(self.project / "another", config={"storage": {"backend": "sqlite"}})
        self.assertEqual(other.instances(), [])
        instance = self.start(other, "plan", self.params)
        self.assertEqual(instance.read()["definition_id"], chosen)
        self.assertEqual(other.instances()[0]["definition_id"], chosen)
        alternative = next(c["definition_id"] for c in items["candidates"] if c["definition_id"] != chosen)
        self.start(self.runtime, "plan", self.params, definition_id=alternative)
        self.assertEqual(self.runtime.definitions("plan")["selected"], chosen)
        self.runtime.definitions("plan", select=alternative, expected_revision=1)
        self.assertEqual(self.start(other, "plan", self.params).read()["definition_id"], alternative)
        self.assertEqual(instance.read()["definition_id"], chosen)
        self.assertFalse((self.project / ".actrell/definitions").exists())

    def test_diff_trials_and_reopen(self):
        first = self.compile()["definition_id"]
        self.data.update(settings={"draft": False})
        second = self.compile()["definition_id"]
        diff = self.runtime.definitions("plan", diff=[first, second])
        self.assertEqual(diff["differences"]["settings"]["draft"], {"before": True, "after": False})
        for backend, key in (("file", first), ("sqlite", second)):
            runtime = Runtime(self.project, config={"storage": {"backend": backend}})
            trial = self.start(runtime, "plan", self.params, definition_id=key, trial=True)
            self.assertEqual(trial.read()["instance_id"], trial.id)
            self.assertFalse(runtime.instances())
            self.assertIsNone(runtime.definitions("plan")["selected"])
            trial.act("record", {"name": "draft", "value": "outline"}, options=ExecutionOptions(view_id=trial.read()["view_id"]))
            trial = Runtime(self.project / "other").open(trial.id)
            self.assertEqual(trial.read("record/draft")["detail"]["value"], "outline")
            opts = ExecutionOptions(view_id=trial.read()["view_id"])
            with self.assertRaises(InvalidRequest):
                trial.act("finish", {"extra": 1}, options=opts)
            self.assertTrue(trial.act("finish", {"result": "done"}, options=opts)["completed"])
            summary, = runtime.trials()
            self.assertEqual(summary["rejections"], 1)
            self.assertEqual(summary["definition_id"], key)
            self.assertTrue(summary["completed"])
            runtime.trials(remove=trial.id)
            self.assertFalse(runtime.trials())
            with self.assertRaises(InvalidState):
                trial.read()
        self.assertFalse((self.project / ".actrell").exists())

    def test_export_import_precedence_and_staleness(self):
        key = self.compile(model="hidden")["definition_id"]
        review_fixture(self.runtime, "plan", self.data)
        self.runtime.definitions("plan", export=key, output=self.source)
        package = self.source / "DEFINITION.json"
        self.assertEqual(set(json.loads(package.read_text())), {
            "definition_id", "architecture_version", "contract_version", "definition"})
        with self.assertRaises(InvalidRequest):
            self.runtime.definitions("plan", export=key, output=self.source)
        self.runtime.definitions("plan", export=key, output=self.source, overwrite=key)
        with TemporaryDirectory() as home, patch.dict(os.environ, ACTRELL_HOME=home):
            target = Path(home) / "architectures/other"
            shutil.copytree(self.source, target)
            runtime = Runtime(self.project)
            info = runtime.architectures("other")
            self.assertEqual(info["version"], self.version)
            self.assertEqual(info["definition_source"], "package")
            old = self.start(runtime, "other", self.params)
            self.assertEqual(old.read()["definition_id"], key)
            alternative = runtime.compile("other", definition={**self.data, "goal": "新"}, version=self.version)
            review_fixture(runtime, "other", {**self.data, "goal": "新"})
            runtime.definitions("other", select=alternative["definition_id"])
            self.assertEqual(self.start(runtime, "other", self.params).read()["goal"], "新")
            self.assertEqual(self.start(runtime, "other", self.params, definition_id=key).read()["goal"], "自主完成")
            (target / "ARCHITECTURE.md").write_text("按目标自主完成新版")
            self.assertEqual(runtime.architectures("other")["diagnostics"][0]["code"], "definition.stale")
            with self.assertRaises(InvalidRequest):
                self.start(runtime, "other", self.params)
            shutil.rmtree(target)
            self.assertEqual(runtime.open(old.id).read()["definition_id"], key)

    def test_review_checklist_history_and_interrupted_publication(self):
        key = self.compile(checklist={"basis": ["按目标"], "gaps": ["未验证"]})["definition_id"]
        report = {"reconstruction": "完成", "differences": [], "checks": [
            {"source": "目标", "implementation": "goal", "scenario": "委托", "result": "完成"}]}
        for checklist, reason in ((None, "未落实"), ({"basis": ["按目标"]}, "缺少编译依据")):
            self.assertEqual(self.compile(checklist=checklist)["definition_id"], key)
            with self.assertRaisesRegex(InvalidRequest, reason):
                self.runtime.definitions("plan", review=key, report=report)
        report["checks"][0]["source"] = "按目标"
        self.runtime.definitions("plan", review=key, report=report)
        self.runtime.definitions("plan", export=key, output=self.source)
        target = self.source / "reviews" / (key + ".json")
        self.assertEqual(len(json.loads(target.read_text())), 3)
        self.assertNotIn("按目标", str(self.runtime.definitions("plan", reconstruct=key)))
        other = review_fixture(self.runtime, "plan", dict(self.data, goal="新目标"))
        from actrell.storage.atomic import write_json

        def interrupt(path, data):
            if path.name == "DEFINITION.json":
                raise OSError("interrupted")
            write_json(path, data)

        with patch("actrell.catalog.definitions.write_json", interrupt), self.assertRaises(OSError):
            self.runtime.definitions("plan", export=other, output=self.source, overwrite=key)
        self.assertEqual(self.runtime.start("plan", self.params)["definition_id"], key)
        self.compile(checklist={"gaps": ["需要重核"]})
        with self.assertRaises(InvalidRequest):
            self.runtime.definitions("plan", select=key)

    def test_package_requires_its_own_matching_approved_history(self):
        key = review_fixture(self.runtime, "plan", self.data)
        self.runtime.definitions("plan", export=key, output=self.source)
        with TemporaryDirectory() as home, patch.dict(os.environ, ACTRELL_HOME=home):
            target = Path(home) / "architectures/other"
            shutil.copytree(self.source, target)
            runtime = Runtime(self.project)
            path = target / "reviews" / (key + ".json")
            rows = json.loads(path.read_text())
            denied = dict(rows[-1], report=dict(rows[-1]["report"], differences=["遗漏"]))
            path.unlink()
            for data in (None, "{", json.dumps([dict(rows[-1], definition_id="other")]),
                         json.dumps([dict(rows[-1], architecture_version="other")]), json.dumps([*rows, denied])):
                if data:
                    path.write_text(data)
                self.assertTrue(runtime.architectures("other")["diagnostics"])
                for attempt in (lambda: runtime.start("other", self.params),
                                lambda: runtime.definitions("other", select=key)):
                    with self.assertRaises((InvalidRequest, InvalidState)):
                        attempt()
            self.assertFalse(runtime.instances())

    def test_local_candidate_cannot_borrow_review_from_invalid_release(self):
        key = review_fixture(self.runtime, "plan", self.data)
        self.runtime.definitions("plan", export=key, output=self.source)
        with TemporaryDirectory() as home, patch.dict(os.environ, ACTRELL_HOME=home):
            target = Path(home) / "architectures/other"
            shutil.copytree(self.source, target)
            runtime = Runtime(self.project)
            runtime.compile("other", definition=self.data, version=self.version)
            package = target / "DEFINITION.json"
            original = package.read_text()
            package.write_text(json.dumps(dict(json.loads(original), scenario="审核材料")))
            with self.assertRaises(InvalidRequest):
                runtime.definitions("other", select=key)
            package.write_text(original)
            (target / "reviews" / (key + ".json")).unlink()
            with self.assertRaises(InvalidRequest):
                runtime.start("other", self.params, definition_id=key)
            review_fixture(runtime, "other", self.data)
            self.assertEqual(runtime.definitions("other", select=key)["definition_id"], key)
