import json
import os
import shutil
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime
from actrell.definitions import Definitions
from . import IsolatedHome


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
        self.data = {"goal": "自主完成", "basis": ["目标"], "rules": ["自主"],
                     "inputs": {"objective": {"type": "string"}}, "dynamic_roles": True}
        self.params = {"objective": "咖啡店"}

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

    def test_damaged_candidate_is_isolated_from_selected_and_new_compilations(self):
        current = self.compile()["definition_id"]
        self.runtime.definitions("plan", select=current)
        self.data["goal"] = "其他候选"
        key = self.compile()["definition_id"]
        store = self.runtime.catalog.store("plan")
        (store.objects / (key + ".json")).write_text("{")
        info = self.runtime.architectures("plan")
        self.assertEqual(info["definition_id"], current)
        self.assertEqual(info["diagnostics"][0]["definition_id"], key)
        self.assertEqual(self.runtime.activate("plan", self.params).context()["definition_id"], current)
        with self.assertRaises(InvalidState):
            self.runtime.activate("plan", self.params, definition_id=key)
        self.data["goal"] = "新候选"
        self.assertTrue(self.compile()["created"])

    def test_untrusted_compilation(self):
        (self.source / "constraints.py").write_text("raise AssertionError()")
        self.version = self.runtime.architectures("plan")["version"]
        for preview in (False, True):
            with self.assertRaises(InvalidRequest) as denied:
                self.compile(check=preview)
            self.assertEqual(denied.exception.code, "architecture.trust_required")
        self.assertFalse((self.home / "definitions").exists())

    def test_concurrent_first_use_and_independent_projects(self):
        def start(title):
            try:
                return self.runtime.activate("plan", self.params, definition={**self.data, "goal": title},
                                             version=self.version).id
            except InvalidRequest as error:
                self.assertEqual(error.code, "definition.conflict")
                return None

        with ThreadPoolExecutor(3) as pool:
            ids = list(pool.map(start, ["A", "B", "C"]))
        self.assertEqual(sum(bool(i) for i in ids), 1)
        items = self.runtime.definitions("plan")
        chosen = items["selected"]
        self.assertEqual(len(items["candidates"]), 3)
        self.assertEqual(items["revision"], 1)
        other = Runtime(self.project / "another", config={"storage": {"backend": "sqlite"}})
        self.assertEqual(other.instances(), [])
        instance = other.activate("plan", self.params)
        self.assertEqual(instance.context()["definition_id"], chosen)
        self.assertEqual(other.instances()[0]["definition_id"], chosen)
        alternative = next(c["definition_id"] for c in items["candidates"] if c["definition_id"] != chosen)
        self.runtime.activate("plan", self.params, definition_id=alternative)
        self.assertEqual(self.runtime.definitions("plan")["selected"], chosen)
        self.runtime.definitions("plan", select=alternative, expected_revision=1)
        self.assertEqual(other.activate("plan", self.params).context()["definition_id"], alternative)
        self.assertEqual(instance.context()["definition_id"], chosen)
        self.assertFalse((self.project / ".actrell/definitions").exists())

    def test_diff_trials_and_reopen(self):
        first = self.compile()["definition_id"]
        self.data.update(dynamic_roles=False, roles={"CEO": {"duties": "管理"}})
        second = self.compile()["definition_id"]
        diff = self.runtime.definitions("plan", diff=[first, second])
        self.assertEqual(diff["differences"]["dynamic_roles"], {"before": True, "after": False})
        self.assertIn("role", diff["effective_permissions"])
        for backend, key in (("file", first), ("sqlite", second)):
            runtime = Runtime(self.project, config={"storage": {"backend": backend}})
            trial = runtime.activate("plan", self.params, definition_id=key, trial=True)
            self.assertEqual(trial.context()["trial_id"], trial.id)
            self.assertFalse(runtime.instances())
            self.assertIsNone(runtime.definitions("plan")["selected"])
            trial.propose({"kind": "draft", "objective": "outline"})
            trial.advance()
            trial = Runtime(self.project / "other").open(trial.id)
            claim = trial.claim()["works"][0]["claim"]
            with self.assertRaises(InvalidRequest):
                trial.submit(claim, {"extra": 1}, options=ExecutionOptions(check=True))
            self.assertEqual(runtime.trials()[0]["rejections"], 0)
            with self.assertRaises(InvalidRequest):
                trial.submit(claim, {"extra": 1})
            trial.submit(claim, {})
            trial.propose({"delivery": {"results": ["R1"], "rationale": "done"}})
            self.assertTrue(trial.advance()["completed"])
            summary, = runtime.trials()
            self.assertEqual(summary["rejections"], 1)
            self.assertEqual(summary["definition_id"], key)
            self.assertEqual(summary["deliverables"], ["R1"])
            runtime.trials(remove=trial.id)
            self.assertFalse(runtime.trials())
            with self.assertRaises(InvalidState):
                trial.context()
        self.assertFalse((self.project / ".actrell").exists())

    def test_export_import_precedence_and_staleness(self):
        key = self.compile(model="hidden")["definition_id"]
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
            old = runtime.activate("other", self.params)
            self.assertEqual(old.context()["definition_id"], key)
            alternative = runtime.compile("other", definition={**self.data, "goal": "新"}, version=self.version)
            runtime.definitions("other", select=alternative["definition_id"])
            self.assertEqual(runtime.activate("other", self.params).context()["goal"], "新")
            self.assertEqual(runtime.activate("other", self.params, definition_id=key).context()["goal"], "自主完成")
            (target / "ARCHITECTURE.md").write_text("按目标自主完成新版")
            self.assertEqual(runtime.architectures("other")["diagnostics"][0]["code"], "definition.stale")
            with self.assertRaises(InvalidRequest):
                runtime.activate("other", self.params)
            shutil.rmtree(target)
            self.assertEqual(runtime.open(old.id).context()["definition_id"], key)
