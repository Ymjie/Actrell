from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path

from actrell import InvalidRequest, Runtime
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
        self.assertIsNone(self.runtime.architectures("plan")["definition"])
        self.data["workflow"] = []
        with self.assertRaises(InvalidRequest):
            self.compile()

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
