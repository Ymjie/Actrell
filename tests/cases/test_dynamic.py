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

    def test_role_authority_and_revoke(self):
        item = self.instance(roles={"CEO": {"duties": "管理", "mutable": ["affiliation"]}},
                             dynamic_roles=True, revoke_claims=True)
        with self.assertRaises(InvalidRequest):
            item.propose({"role": {"name": "CEO", "version": 1, "status": "retired"}})
        item.propose({"role": {"name": "CEO", "version": 1, "affiliation": "董事会"}})
        item.propose({"role": {"name": "研究", "duties": "探索"}})
        token = assign(item, "探索", role="研究")
        item.propose({"role": {"name": "研究", "status": "paused", "version": 1}})
        with self.assertRaises(InvalidState):
            item.submit(token, {})
        item.propose({"role": {"name": "研究", "status": "active", "version": 2}})
        self.assertEqual(item.context("roles")["detail"]["研究"]["version"], 3)

    def test_type_and_resources(self):
        item = self.instance(permissions={"resource": True}, parallel=3, ceiling=4, limits={"survey": 2})
        item.propose({"work_type": {"name": "survey", "submission": {"count": {"type": "integer"}}}})
        for _ in range(3):
            item.propose({"kind": "survey", "objective": "sample"})
        item.advance()
        first, second = item.claim()["works"]
        item.propose({"work_type": {"name": "survey", "version": 1, "submission": {"notes": {"type": "string"}}}})
        with self.assertRaises(InvalidRequest):
            item.propose({"resource": {"limit": 5, "reason": "test"}})
        item.propose({"resource": {"limit": 1, "reason": "adjust"}})
        item.submit(first["claim"], {"count": 1})
        self.assertEqual(item.claim()["works"], [])
        item.submit(second["claim"], {"count": 2})
        last = item.claim()["works"][0]
        self.assertEqual(last["type_version"], 2)
        item.submit(last["claim"], {"notes": "ok"})
        item.propose({"work_type": {"name": "survey", "version": 2, "status": "retired"}})
        with self.assertRaises(InvalidRequest):
            item.propose({"kind": "survey", "objective": "sample"})
