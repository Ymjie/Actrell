import multiprocessing
import unittest
from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory

from actrell import ExecutionOptions, InvalidState, RevisionConflict, Runtime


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
        item = self.runtime.activate("task-submission-review", {"outcome": "核对", "independent_review": True})
        run = item.execute
        run("create_task", {"title": "核对金额", "owner": "A"})
        run("create_task", {"title": "复查"})
        run("submit", {"task_id": "T1", "result": "100"})
        self.assertNotIn("accept", item.describe()["actions"])
        with self.assertRaises(InvalidState):
            run("accept", {"task_id": "T1"})
        review = {"task_id": "T1", "verdict": "fail", "basis": "重新核算"}
        with self.assertRaisesRegex(ValueError, "contributed"):
            run("review", {**review, "reviewer": "A"})
        run("review", {**review, "reviewer": "B"})
        run("reject", {"task_id": "T1", "reason": "含重复项"})
        run("submit", {"task_id": "T1", "result": "80"})
        run("review", {**review, "reviewer": "B", "verdict": "pass"})
        run("accept", {"task_id": "T1"})
        self.assertNotIn("finish", item.describe()["actions"])
        with self.assertRaises(InvalidState):
            run("finish")
        run("withdraw", {"task_id": "T2", "reason": "已复核"})
        self.assertEqual(run("finish")["result"]["tasks"], ["T1"])
        history = run("tasks", {"task_id": "T1"})["result"]["submissions"]
        self.assertEqual([row["decision"]["status"] for row in history], ["rejected", "accepted"])
        with self.assertRaises(InvalidState):
            run("create_task", {"title": "重新核算"})

    def test_reviews_stay_with_the_exact_submission_after_reopen(self):
        item = self.runtime.activate("task-submission-review", {"outcome": "核对", "independent_review": True})
        item.execute("create_task", {"title": "检查", "owner": "A"})
        submitted = item.execute("submit", {"task_id": "T1", "result": "first"})["result"]
        brief = item.execute("assignment", {"task_id": "T1"})
        self.assertEqual(brief["result"]["submission"]["submission_id"], submitted["submission_id"])
        options = ExecutionOptions(expected_revision=brief["revision"])
        review = {"task_id": "T1", "verdict": "pass", "reviewer": "B", "basis": "ok"}
        item.execute("review", review, options=options)
        self.assertIn("accept", item.describe()["actions"])
        item.execute("reject", {"task_id": "T1", "reason": "scope changed"})
        item.execute("submit", {"task_id": "T1", "result": "second"})
        item = Runtime(self.runtime.root).open(item.id)
        with self.assertRaises(RevisionConflict):
            item.execute("review", review, options=options)
        self.assertNotIn("accept", item.describe()["actions"])
        with self.assertRaises(InvalidState):
            item.execute("accept", {"task_id": "T1"})
        first, second = item.execute("tasks", {"task_id": "T1"})["result"]["submissions"]
        self.assertNotEqual(first["submission_id"], second["submission_id"])
        self.assertEqual(first["reviews"][0]["verdict"], "pass")
        self.assertEqual(second["reviews"], [])
        brief = item.execute("assignment", {"task_id": "T1"})
        self.assertEqual(brief["result"]["submission"]["submission_id"], second["submission_id"])
        item.execute("review", review, options=ExecutionOptions(expected_revision=brief["revision"]))
        item.execute("accept", {"task_id": "T1"})
        item.execute("finish")

    def test_delegated_version_scope_and_replacement(self):
        item = self.runtime.activate("task-submission-review", {"outcome": "核对", "expected": ["report"]})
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
        self.assertNotIn("report", item.state["artifacts"]["latest"])
        run("submit", {"task_id": "T2", "result": "原件尚未采纳，来件受阻"})
        run("review", {"task_id": "T2", "verdict": "fail", "basis": "引用未采纳原件"})
        run("reject", {"task_id": "T2", "reason": "上游通过后修订"})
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
        self.assertEqual(item.context()["context"]["collaboration"]["outstanding_outputs"], ["report"])
        run("accept", {"task_id": "T2"})
        self.assertEqual(item.context()["context"]["collaboration"]["outstanding_outputs"], [])
        with self.assertRaisesRegex(ValueError, "only accepted"):
            run("finish", {"versions": ["report@2", "other@1"]})
        history = run("tasks", {"task_id": "T2"})["result"]["submissions"]
        self.assertEqual([row["versions"] for row in history], [[], ["report@1"], ["report@2"]])
        self.assertEqual(run("finish", {"versions": ["report@2"]})["result"],
                         {"tasks": ["T1", "T2"], "versions": ["report@2"]})

    def test_guard_is_rechecked_for_the_selected_object(self):
        work = self.runtime.activate("task-submission-review", {"outcome": "check", "independent_review": True})
        for key in ("T1", "T2"):
            work.execute("create_task", {"title": key, "owner": "A"})
            work.execute("submit", {"task_id": key, "result": "ready"})
        work.execute("review", {"task_id": "T2", "verdict": "pass", "reviewer": "B", "basis": "ok"})
        self.assertEqual(work.describe("accept")["examples"], [{"task_id": "T2"}])
        before = work.state
        with self.assertRaises(ValueError):
            work.execute("accept", {"task_id": "T1"})
        with self.assertRaises(ValueError):
            work.execute("reject", {"task_id": "T1", "reason": " "})
        self.assertEqual(work.state, before)
        work.execute("accept", {"task_id": "T2"})
        self.assertNotIn("accept", work.describe()["actions"])
        with self.assertRaises(ValueError):
            work.execute("assignment", {"task_id": "T2"})

    def test_fact_history_board_and_finish(self):
        item = self.runtime.activate("shared-workboard", {"outcome": "探索"})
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
        self.assertEqual(item.context()["context"]["collaboration"]["claimed"], {"B1": "B"})
        with self.assertRaises(InvalidState):
            run("finish", {"basis": "核对"})
        run("done", {"item_id": "B1", "result": "已分析"})
        cursor = run("board")["result"]["cursor"]
        run("challenge", {"text": "数值？"})
        self.assertEqual(item.context()["context"]["collaboration"]["disputed"], ["B3"])
        with self.assertRaises(InvalidState):
            run("finish", {"basis": "核对"})
        run("note", {"text": "检查单位"})
        run("resolve", {"item_id": "B3", "resolution": "单位一致"})
        changes = run("board", {"since": cursor})["result"]["events"]
        self.assertEqual([e["event"] for e in changes], ["challenge", "note", "resolve"])
        self.assertEqual(run("finish", {"basis": "核对"})["result"]["evidence"], ["E1"])
        self.assertEqual(item.state["status"], "complete")
        self.assertIn("board", item.context()["context"]["collaboration"]["instructions"][0])
        self.assertTrue(all(spec["read_only"] for spec in item.describe()["actions"].values()))

    def test_reassign_withdrawn_output_and_review_ancestry(self):
        item = self.runtime.activate("task-submission-review", {"outcome": "核对", "independent_review": True})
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
        self.assertEqual(item.context()["context"]["tasks"]["T3"]["contributors"], ["A", "C"])
        brief = run("assignment", {"task_id": "T3"})["result"]
        self.assertEqual(brief["contributors"], ["A", "C"])
        self.assertIn("主 Agent", brief["instructions"])
        self.assertEqual(brief["references"], {"report@1": "result"})
        with self.assertRaisesRegex(ValueError, "contributed"):
            run("review", {"task_id": "T3", "reviewer": "A", "verdict": "pass", "basis": "通过"})

    def test_review_applies_to_one_evidence_and_its_sources(self):
        item = self.runtime.activate("shared-workboard", {
            "outcome": "核对", "expected": ["report"], "independent_review": True,
        })
        run = item.execute
        run("publish", {"author": "A", "name": "input", "ref": "source"})
        run("publish", {"author": "B", "name": "report", "ref": "final", "sources": ["input@1"]})
        evidence = {"author": "C", "versions": ["report@1"], "basis": "清单"}
        self.assertEqual(item.context()["context"]["collaboration"]["outstanding_outputs"], ["report"])
        run("evidence", evidence)
        self.assertEqual(item.context()["context"]["collaboration"]["outstanding_outputs"], [])
        brief = run("review_brief")["result"]
        self.assertEqual(brief["contributors"], ["A", "B", "C"])
        self.assertEqual(brief["references"], {"report@1": "final"})
        review = {"verdict": "pass", "basis": "复算一致"}
        for name in ("A", "B", "C"):
            with self.assertRaisesRegex(ValueError, "contributed"):
                run("review", {**review, "reviewer": name})
        run("review", {**review, "reviewer": "D"})
        run("evidence", {**evidence, "basis": "修订清单"})
        self.assertNotIn("finish", item.describe()["actions"])
        with self.assertRaises(InvalidState):
            run("finish")
        run("review", {**review, "reviewer": "D"})
        self.assertEqual(run("finish")["result"]["evidence"], ["E2"])

    def test_delegated_guidance_and_current_examples(self):
        item = self.runtime.activate("task-submission-review", {
            "outcome": "核对", "independent_review": True, "constraints": ["只读原件"],
        })
        run = item.execute
        self.assertNotIn("assignment", item.describe()["actions"])
        run("create_task", {"title": "原件", "expected": ["raw"], "question": "总数？", "responsibility": "计数"})
        run("create_task", {"title": "复算", "owner": "B"})
        tasks = item.context()["context"]["tasks"]
        self.assertEqual((tasks["T1"]["next"], tasks["T2"]["next"]), ("assign", "execute"))
        brief = run("assignment", item.describe("assignment")["examples"][0])["result"]
        self.assertEqual(brief["constraints"], ["只读原件"])
        self.assertIn("主 Agent", brief["instructions"])
        self.assertEqual((brief["question"], brief["responsibility"], brief["expected"]), ("总数？", "计数", ["raw"]))
        run("publish", {"task_id": "T1", "name": "raw", "ref": "data", "author": "D"})
        sample = item.describe("submit")["examples"][0]
        self.assertEqual(sample["versions"], ["raw@1"])
        run("submit", {**sample, "submitter": "A"})
        self.assertEqual(item.context()["context"]["tasks"]["T1"]["next"], "review")
        run("reject", {"task_id": "T1", "reason": "重新计数"})
        self.assertEqual(item.context()["context"]["tasks"]["T1"]["next"], "revise")
        self.assertEqual(run("assignment", {"task_id": "T1"})["result"]["revision"]["reason"], "重新计数")
        run("submit", {**sample, "submitter": "A"})
        run("review", {"task_id": "T1", "verdict": "pass", "basis": "复算", "reviewer": "C"})
        self.assertEqual(item.context()["context"]["tasks"]["T1"]["next"], "accept")
        run("accept", item.describe("accept")["examples"][0])
        self.assertEqual(item.describe("assignment")["examples"], [{"task_id": "T2"}])
        run("withdraw", {"task_id": "T2", "reason": "已复核"})
        run("finish")
        self.assertTrue(all(spec["read_only"] for spec in item.describe()["actions"].values()))

    def test_text_only_and_uncovered_criteria(self):
        item = self.runtime.activate("task-submission-review", {"outcome": "核对", "criteria": ["金额", "件数"]})
        item.execute("create_task", item.describe("create_task")["examples"][0])
        self.assertEqual(item.execute("assignment", {"task_id": "T1"})["result"]["expected"], [])
        item.execute("submit", {"task_id": "T1", "result": "24 元", "criteria": ["金额"]})
        item.execute("accept", {"task_id": "T1"})
        progress = item.context()["context"]["collaboration"]
        self.assertEqual(progress["uncovered_criteria"], ["件数"])
        self.assertEqual(progress["outstanding_outputs"], [])
        self.assertNotIn("finish", item.describe()["actions"])
        item.execute("create_task", {"title": "核对件数"})
        sample = item.describe("submit")["examples"][0]
        self.assertEqual((sample["task_id"], sample["criteria"]), ("T2", ["件数"]))
        item.execute("submit", {**sample, "result": "3 件"})
        item.execute("accept", {"task_id": "T2"})
        self.assertEqual(item.execute("finish")["result"]["versions"], [])

    def test_shared_guidance_tracks_open_items_and_stale_evidence(self):
        item = self.runtime.activate("shared-workboard", {"outcome": "检查", "independent_review": True})
        run = item.execute
        run("offer", {"text": "复算"})
        run("add_fact", {"title": "件数", "status": "open"})
        info = item.context()["context"]["collaboration"]
        self.assertEqual((info["open"], info["questions"]), (["B1"], ["F1"]))
        run("claim", item.describe("claim")["examples"][0])
        self.assertNotIn("claim", item.describe()["actions"])
        run("done", item.describe("done")["examples"][0])
        run("update_fact", item.describe("update_fact")["examples"][0])
        self.assertEqual(item.context()["context"]["collaboration"]["questions"], [])
        run("publish", {"name": "raw", "ref": "原件", "author": "甲"})
        run("evidence", {"versions": ["raw@1"], "basis": "复算"})
        self.assertEqual(run("review_brief")["result"]["status"], "unnamed")
        self.assertNotIn("review", item.describe()["actions"])
        run("evidence", {"versions": ["raw@1"], "basis": "复算", "author": "乙"})
        self.assertEqual(item.describe("review")["examples"][0]["criterion"], "检查")
        run("review", {"verdict": "pass", "basis": "一致", "reviewer": "丙"})
        self.assertIn("finish", item.describe()["actions"])
        run("publish", {"name": "raw", "ref": "修订", "author": "甲"})
        self.assertEqual(item.context()["context"]["collaboration"]["evidence"], {"E2": "outdated"})
        self.assertNotIn("finish", item.describe()["actions"])

    def test_processes_compete_for_one_item(self):
        item = self.runtime.activate("shared-workboard", {"outcome": "核对"})
        item.execute("offer", {"text": "检查"})
        with ProcessPoolExecutor(2, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = [pool.submit(claim, self.runtime.root, item.id, name) for name in ("A", "B")]
            winners = [value for f in futures if (value := f.result()) is not None]
        self.assertEqual(winners, [item.state["items"]["B1"]["owner"]])
        self.assertEqual(item.context()["revision"], 3)
        item.execute("done", {"item_id": "B1", "result": "核对"})
        item.execute("finish", {"basis": "一致"})
