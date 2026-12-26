import multiprocessing
import unittest
from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory

from actrell import InvalidRequest, InvalidState, Runtime


def take(item, objective=None):
    active = item.advance()["active"]
    row = next(w for w in active if objective is None or objective in w["objective"])
    if row["status"] == "ready":
        return item.claim(work_id=row["work_id"])["works"][0]
    return item.context(row["work_id"])["work"]


def send(item, form, objective=None, **fields):
    work = take(item, objective)
    return item.submit(work["claim"], fields, form=form)


def compete(root, key, work):
    try:
        return Runtime(root).open(key).claim(work_id=work)["works"][0]["claim"]
    except InvalidState:
        return None


class CollaborationTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.runtime = Runtime(root.name)

    def tasks(self, **params):
        return self.runtime.activate("task-submission-review", {"outcome": "核验", **params})

    def board(self, **params):
        return self.runtime.activate("shared-workboard", {"outcome": "核验", **params})

    def test_review_exact_submission_after_reopen(self):
        item = self.tasks(independent_review=True)
        with self.assertRaises(InvalidRequest):
            item.propose({"objective": "覆盖", "submission": {"task_id": {"type": "string"}}})
        self.assertFalse(item.state["tasks"])
        item.propose({"objective": "检查", "inputs": {"owner": "A"}})
        send(item, "deliver", result="first")
        review = take(item)
        self.assertNotIn("accept", review["forms"])
        with self.assertRaisesRegex(ValueError, "contributed"):
            send(item, "review", reviewer="A", verdict="pass", basis="ok")
        send(item, "review", reviewer="B", verdict="pass", basis="ok")
        self.assertIn("accept", take(item)["forms"])
        send(item, "reject", reason="scope changed")
        self.assertEqual(take(item)["details"]["revision"]["reason"], "scope changed")
        send(item, "deliver", result="second")
        item = self.runtime.open(item.id)
        latest = take(item)
        self.assertNotIn("accept", latest["forms"])
        self.assertNotEqual(latest["details"]["submission"], review["details"]["submission"])
        with self.assertRaises(InvalidState):
            item.submit(review["claim"], {"basis": "old", "verdict": "pass"}, form="review")
        first, second = item.context("T1")["value"]["submissions"]
        self.assertTrue(first["reviews"])
        self.assertFalse(second["reviews"])
        send(item, "review", reviewer="C", verdict="pass", basis="new")
        send(item, "accept")
        send(item, "finish")
        self.assertTrue(item.advance()["completed"])

    def test_rework_preserves_dynamic_contract(self):
        item = self.tasks()
        item.propose({"objective": "核对", "submission": {"amount": {"type": "integer"}}})
        ref = send(item, "deliver", result="first", amount=1)["result_id"]
        self.assertEqual(take(item)["materials"], [ref])
        send(item, "reject", reason="重算")
        with self.assertRaises(InvalidRequest):
            send(item, "deliver", result="second")
        updated = send(item, "deliver", result="second", amount=2)["result_id"]
        self.assertEqual(take(item)["materials"], [updated])
        self.assertEqual(item.context(ref)["result"]["values"]["amount"], 1)

    def test_delegated_versions_and_review_ancestry(self):
        item = self.tasks(expected=["report"], independent_review=True)
        for name in ["raw", "report"]:
            item.propose({"objective": name, "inputs": {"expected": [name], "owner": name}})
        first = take(item, "raw")
        token = first["claim"]
        with self.assertRaisesRegex(ValueError, "missing task"):
            item.submit(token, {"result": "ok"}, form="deliver")
        response = send(item, "publish", "raw", name="raw", ref="a", author="P")
        self.assertNotEqual(token, response["work"]["claim"])
        with self.assertRaises(InvalidState):
            item.submit(token, form="withdraw", params={"reason": "late"})
        send(item, "deliver", "raw", result="ok", versions=["raw@1"])
        with self.assertRaisesRegex(ValueError, "outside accepted"):
            send(item, "publish", "report", name="report", ref="b", sources=["raw@1"])
        send(item, "review", "raw", reviewer="Z", verdict="pass", basis="ok")
        send(item, "accept", "raw")
        send(item, "publish", "report", name="report", ref="b", sources=["raw@1"], author="B")
        send(item, "deliver", "report", result="ok", versions=["report@1"])
        with self.assertRaisesRegex(ValueError, "contributed"):
            send(item, "review", reviewer="P", verdict="pass", basis="old")
        send(item, "review", reviewer="Y", verdict="pass", basis="ok")
        send(item, "accept")
        send(item, "finish")
        self.assertIn("report@1", item.advance()["result"]["versions"])

    def test_text_only_and_uncovered_criteria(self):
        item = self.tasks(criteria=["金额", "数量"])
        item.propose({"objective": "核对"})
        send(item, "deliver", result="24 元", criteria=["金额"])
        send(item, "accept")
        view = item.advance()
        self.assertEqual(view["context"]["gaps"]["uncovered_criteria"], ["数量"])
        self.assertEqual(view["progress"]["ready"], 0)
        item.propose({"objective": "核对件数"})
        send(item, "deliver", result="3 件", criteria=["数量"])
        send(item, "accept")
        send(item, "finish")
        self.assertEqual(item.advance()["result"]["versions"], [])

    def test_withdraw_and_reassign(self):
        item = self.tasks(expected=["draft"])
        item.propose({"objective": "旧稿"})
        send(item, "publish", name="draft", ref="a")
        send(item, "withdraw", reason="变更")
        item.propose({"objective": "新稿"})
        send(item, "publish", name="draft", ref="b")
        send(item, "deliver", result="ok", versions=["draft@2"])
        send(item, "accept")
        send(item, "finish")
        self.assertEqual(item.advance()["result"]["versions"], ["draft@2"])

    def test_fact_history_board_and_finish(self):
        item = self.board()
        send(item, "add_fact", title="核对", status="open")
        send(item, "update_fact", fact_id="F1", status="resolved")
        self.assertEqual(len(item.context("facts")["value"]), 2)
        send(item, "challenge", text="问题")
        with self.assertRaises(InvalidRequest):
            send(item, "finish", basis="早")
        send(item, "resolve", item_id="B1", resolution="已处理")
        send(item, "finish", basis="一致")
        self.assertTrue(item.advance()["completed"])
        self.assertEqual(item.context("board")["value"]["items"]["B1"]["status"], "resolved")

    def test_review_applies_to_exact_evidence_and_its_sources(self):
        item = self.board(independent_review=True, expected=["report"])
        send(item, "publish", name="raw", ref="a", author="A")
        send(item, "publish", name="report", ref="b", author="B", sources=["raw@1"])
        send(item, "evidence", basis="checked", versions=["report@1"], author="C")
        self.assertEqual(item.context("E1")["value"]["contributors"], list("ABC"))
        with self.assertRaisesRegex(ValueError, "contributed"):
            send(item, "review-E1", reviewer="A", verdict="pass", basis="ok")
        send(item, "review-E1", reviewer="D", verdict="pass", basis="ok")
        self.assertIn("finish", take(item)["forms"])
        send(item, "publish", name="raw", ref="a2", author="A")
        self.assertNotIn("finish", take(item)["forms"])
        self.assertNotIn("review-E1", take(item)["forms"])
        send(item, "publish", name="report", ref="b2", author="B", sources=["raw@2"])
        send(item, "evidence", basis="v2", versions=["report@2"], author="C")
        send(item, "review-E2", reviewer="D", verdict="pass", basis="ok")
        send(item, "finish")
        self.assertEqual(item.advance()["result"]["evidence"], ["E2"])

    def test_processes_compete_for_one_item(self):
        item = self.board()
        key = item.propose({"objective": "检查"})["work_id"]
        item.advance()
        with ProcessPoolExecutor(2, mp_context=multiprocessing.get_context("spawn")) as pool:
            futures = [pool.submit(compete, self.runtime.root, item.id, key) for _ in range(2)]
            claims = list(filter(None, (f.result() for f in futures)))
        self.assertEqual(len(claims), 1)
        item.submit(claims[0], {"result": "核对"}, by="A")
        self.assertEqual(item.context("board")["value"]["items"]["B1"]["owner"], "A")
        send(item, "note", text="记录")
        send(item, "finish", basis="一致")
        self.assertTrue(item.advance()["completed"])
