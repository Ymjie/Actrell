import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime
from .test_catalog import BASIC
from .test_protocol import assign, start


class Dynamic(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        folder = self.root / "actrell_architectures/team"
        folder.mkdir(parents=True)
        (folder / "ARCHITECTURE.md").write_text("自主交付")
        self.runtime = Runtime(self.root)

    def instance(self, **settings):
        return start(self.runtime, "team", {**BASIC, **settings})

    def test_business_history(self):
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.root, config={"storage": {"backend": backend, "path": backend}})
            item = start(runtime, "team", {**BASIC, "permissions": {"business": ["A"]}})
            proposal = {"name": "方向", "schema": {"type": "object"}, "value": {"组": ["A"]}}
            with self.assertRaises(InvalidRequest):
                item.propose({"business": proposal})
            proposal["by"] = "A"
            item.propose({"business": proposal}, options=ExecutionOptions(check=True))
            self.assertFalse(item.context("business")["detail"])
            item.propose({"business": proposal})
            item.memory(content="自由记录")
            item = runtime.open(item.id)
            with self.assertRaises(InvalidRequest):
                item.propose({"business": {**proposal, "value": 0, "version": 1}})
            item.propose({"business": {**proposal, "value": {}, "version": 1}})
            self.assertEqual(item.context("H2")["detail"]["before"]["value"], {"组": ["A"]})
            self.assertEqual(item.context("business")["detail"]["方向"]["version"], 2)

    def test_change_review_rechecks_version(self):
        item = self.instance(roles={"审核": {"duties": "独立判断"}}, approvals={"business": "审核"})
        data = {"business": {"name": "方向", "value": "new", "by": "A"}}
        for _ in range(2):
            self.assertIn("pending", item.propose(data))
        item.advance()
        self.assertEqual(item.claim(by="A")["works"], [])
        first, second = item.claim(by="B")["works"]
        approved = {"approved": True, "reason": "ok"}
        self.assertFalse(item.context("business")["detail"])
        item.submit(first["claim"], approved)
        with self.assertRaisesRegex(InvalidRequest, "version"):
            item.submit(second["claim"], approved)
        item.submit(second["claim"], {"approved": False, "reason": "expired"})
        self.assertEqual(item.context("H1")["detail"]["reviewer"], "B")
