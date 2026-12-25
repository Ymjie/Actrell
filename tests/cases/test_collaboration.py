import multiprocessing
import unittest
from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory

from trellis import InvalidState, Runtime


def claim(root, instance_id, owner):
    instance = Runtime(root).open(instance_id)
    try:
        instance.execute("claim", {"item_id": "B1", "owner": owner})
    except InvalidState:
        if "claim" in instance.describe()["actions"]:
            raise
        return None
    return owner


class CollaborationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runtime = Runtime(tmp.name)

    def test_delegated_revision_review_and_text(self):
        item = self.runtime.activate("delegated-work", {"outcome": "核对", "independent_review": True})
        run = item.execute
        run("create_task", {"title": "核对金额", "owner": "A"})
        run("create_task", {"title": "复查"})
        run("submit", {"task_id": "T1", "result": "100"})
        with self.assertRaisesRegex(ValueError, "passing review"):
            run("accept", {"task_id": "T1"})
        review = {"task_id": "T1", "verdict": "fail", "basis": "重新核算"}
        with self.assertRaisesRegex(ValueError, "contributed"):
            run("review", {**review, "reviewer": "A"})
        run("review", {**review, "reviewer": "B"})
        run("reject", {"task_id": "T1", "reason": "含重复项"})
        run("submit", {"task_id": "T1", "result": "80"})
        run("review", {**review, "reviewer": "B", "verdict": "pass"})
        run("accept", {"task_id": "T1"})
        with self.assertRaisesRegex(ValueError, "pending task"):
            run("finish")
        run("withdraw", {"task_id": "T2", "reason": "已复核"})
        self.assertEqual(run("finish")["result"]["tasks"], ["T1"])
        history = run("tasks", {"task_id": "T1"})["result"]["submissions"]
        self.assertEqual([row["decision"]["status"] for row in history], ["rejected", "accepted"])
        with self.assertRaises(InvalidState):
            run("create_task", {"title": "重新核算"})

    def test_delegated_version_scope_and_replacement(self):
        item = self.runtime.activate("delegated-work", {"outcome": "核对", "expected": ["report"]})
        run = item.execute
        run("create_task", {"title": "原始材料", "expected": ["orders"]})
        run("create_task", {"title": "报告"})
        run("publish", {"task_id": "T1", "name": "orders", "ref": "in"})
        run("publish", {"task_id": "T1", "name": "other", "ref": "notes"})
        with self.assertRaisesRegex(ValueError, "missing task outputs"):
            run("submit", {"task_id": "T1", "result": "缺少版本"})
        publication = {"task_id": "T2", "name": "report", "ref": "out", "sources": ["orders@1"]}
        with self.assertRaises(ValueError):
            run("publish", publication)
        self.assertNotIn("report", item.state["latest"])
        run("submit", {"task_id": "T1", "result": "已核实", "versions": ["orders@1"]})
        run("accept", {"task_id": "T1"})
        with self.assertRaisesRegex(ValueError, "outside accepted"):
            run("publish", {**publication, "sources": ["other@1"]})
        run("publish", publication)
        run("submit", {"task_id": "T2", "result": "初版", "versions": ["report@1"]})
        run("reject", {"task_id": "T2", "reason": "修正"})
        run("publish", {**publication, "ref": "out2"})
        with self.assertRaisesRegex(ValueError, "outdated"):
            run("submit", {"task_id": "T2", "result": "终版", "versions": ["report@1"]})
        run("submit", {"task_id": "T2", "result": "终版", "versions": ["report@2"]})
        run("accept", {"task_id": "T2"})
        with self.assertRaisesRegex(ValueError, "only accepted"):
            run("finish", {"versions": ["report@2", "other@1"]})
        self.assertEqual(run("finish", {"versions": ["report@2"]})["result"]["versions"], ["report@2"])

    def test_fact_history_board_and_finish(self):
        item = self.runtime.activate("shared-work", {"outcome": "探索"})
        run = item.execute
        run("add_fact", {"title": "cost", "status": "open", "tags": ["A"], "author": "Alice"})
        self.assertEqual(len(run("questions")["result"]), 1)
        run("update_fact", {"fact_id": "F1", "summary": "15", "status": "resolved", "author": "Bob"})
        history = run("facts", {"history": True, "tag": "A", "query": "COST"})["result"]
        self.assertEqual([f["author"] for f in history], ["Alice", "Bob"])
        self.assertEqual(run("questions")["result"], [])
        run("offer", {"text": "分析"})
        run("offer", {"text": "可选建议"})
        run("claim", {"item_id": "B1"})
        run("release", {"item_id": "B1"})
        run("claim", {"item_id": "B1", "owner": "B"})
        with self.assertRaisesRegex(ValueError, "B1"):
            run("finish", {"basis": "核对"})
        run("done", {"item_id": "B1", "result": "已分析"})
        cursor = run("board")["result"]["cursor"]
        run("challenge", {"text": "数值？"})
        with self.assertRaisesRegex(ValueError, "B3"):
            run("finish", {"basis": "核对"})
        run("note", {"text": "检查单位"})
        run("resolve", {"item_id": "B3", "resolution": "单位一致"})
        changes = run("board", {"since": cursor})["result"]["events"]
        self.assertEqual([e["event"] for e in changes], ["challenge", "note", "resolve"])
        self.assertEqual(run("finish", {"basis": "核对"})["result"]["evidence"], ["E1"])
        self.assertEqual(item.state["status"], "complete")

    def test_reassign_withdrawn_output_and_review_ancestry(self):
        item = self.runtime.activate("delegated-work", {"outcome": "核对", "independent_review": True})
        run = item.execute
        for title in ("初稿", "改版", "汇总"):
            run("create_task", {"title": title})
        run("publish", {"task_id": "T1", "name": "raw", "ref": "draft"})
        run("withdraw", {"task_id": "T1", "reason": "重新分配"})
        run("publish", {"task_id": "T2", "name": "raw", "ref": "source"})
        run("submit", {"task_id": "T2", "result": "原件", "versions": ["raw@2"], "submitter": "A"})
        run("review", {"task_id": "T2", "reviewer": "B", "verdict": "pass", "basis": "通过"})
        run("accept", {"task_id": "T2"})
        run("publish", {"task_id": "T3", "name": "report", "ref": "result", "sources": ["raw@2"]})
        run("submit", {"task_id": "T3", "result": "成品", "versions": ["report@1"], "submitter": "C"})
        with self.assertRaisesRegex(ValueError, "contributed"):
            run("review", {"task_id": "T3", "reviewer": "A", "verdict": "pass", "basis": "通过"})

    def test_review_applies_to_one_evidence_and_its_sources(self):
        item = self.runtime.activate("shared-work", {
            "outcome": "核对", "expected": ["report"], "independent_review": True,
        })
        run = item.execute
        run("publish", {"author": "A", "name": "input", "ref": "source"})
        run("publish", {"author": "B", "name": "report", "ref": "final", "sources": ["input@1"]})
        evidence = {"author": "C", "versions": ["report@1"], "basis": "清单"}
        run("evidence", evidence)
        review = {"verdict": "pass", "basis": "复算一致"}
        for name in ("A", "B", "C"):
            with self.assertRaisesRegex(ValueError, "contributed"):
                run("review", {**review, "reviewer": name})
        run("review", {**review, "reviewer": "D"})
        run("evidence", {**evidence, "basis": "修订清单"})
        with self.assertRaisesRegex(ValueError, "passing review"):
            run("finish")
        run("review", {**review, "reviewer": "D"})
        self.assertEqual(run("finish")["result"]["evidence"], ["E2"])

    def test_processes_compete_for_one_item(self):
        item = self.runtime.activate("shared-work", {"outcome": "核对"})
        item.execute("offer", {"text": "检查"})
        with ProcessPoolExecutor(2, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = [pool.submit(claim, self.runtime.root, item.id, name) for name in ("A", "B")]
            winners = [value for f in futures if (value := f.result()) is not None]
        self.assertEqual(winners, [item.state["items"]["B1"]["owner"]])
        self.assertEqual(item.context()["revision"], 3)
        item.execute("done", {"item_id": "B1", "result": "核对"})
        item.execute("finish", {"basis": "一致"})
