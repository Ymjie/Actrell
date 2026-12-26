import unittest
from tempfile import TemporaryDirectory

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime


ANSWER = {"conclusion": "核对已提供资料", "evidence": [{"source": "input.txt", "content": "实测"}]}


class ResearchTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.runtime = Runtime(root.name)

    def test_rolling_capacity_then_brief(self):
        item = self.runtime.activate("research-brief", {"topic": "器材", "questions": list("abcdefghij")})
        for key, question in item.context()["context"]["questions"].items():
            item.propose({"objective": question, "inputs": {"question": key}})
        running = []
        refs = []
        for count, finished in ((5, 3), (3, 5), (2, 2)):
            progress = item.advance()["progress"]
            self.assertEqual(progress["running"], len(running))
            self.assertEqual(progress["ready"], count)
            self.assertFalse(item.advance()["advanced"])
            running.extend(item.claim()["works"])
            self.assertLessEqual(len(running), 5)
            for _ in range(finished):
                refs.append(item.submit(running.pop(0)["claim"], ANSWER)["result_id"])
        self.assertFalse(item.advance()["completed"])
        item.propose({"kind": "brief", "objective": "整理简报"})
        item.advance()
        token = item.claim()["works"][0]["claim"]
        data = {"report": "简报", "references": refs[1:], "basis": "覆盖十题"}
        with self.assertRaises(ValueError):
            item.submit(token, data)
        data["references"] = refs
        self.assertNotIn("completed", item.submit(token, data))
        self.assertTrue(item.advance(options=ExecutionOptions(check=True))["would_complete"])
        final = item.advance()
        self.assertTrue(final["completed"])
        self.assertEqual(final["result"]["references"], refs)
        with self.assertRaises(InvalidState):
            item.propose({"objective": "更多"})

    def test_rejected_review_keeps_original_out_of_coverage(self):
        item = self.runtime.activate("research-brief", {"topic": "比价", "questions": ["价格"]})
        item.propose({"objective": "调研", "inputs": {"question": "Q1"}, "review": True})
        item.advance()
        original = item.submit(item.claim()["works"][0]["claim"], ANSWER, by="A")
        review = item.claim(work_id=original["review_work"])["works"][0]
        decision = item.submit(review["claim"], {"verdict": "fail", "basis": "缺口"}, by="B")
        self.assertEqual(item.context(decision["result_id"])["result"]["review_of"], original["result_id"])
        view = item.advance()
        self.assertEqual(view["context"]["unanswered"], ["Q1"])
        self.assertNotIn("brief", view["proposal"]["kinds"])
        with self.assertRaises(InvalidRequest):
            item.propose({"objective": "引用被拒成果", "materials": [original["result_id"]]})

    def test_open_dynamic_fields_and_exact_review(self):
        item = self.runtime.activate("research-brief", {"topic": "价格"})
        with self.assertRaises(InvalidRequest):
            item.propose({"objective": "比较", "submission": {"evidence": {"type": "boolean"}}})
        row = {"type": "object", "fields": {"amount": {"type": "number"}}}
        item.propose({"objective": "比较", "review": True, "acceptance": ["口径一致"],
                      "submission": {"cost": {"type": "array", "items": row, "minItems": 1}}})
        item.advance()
        token = item.claim()["works"][0]["claim"]
        with self.assertRaises(InvalidRequest) as error:
            item.submit(token, {**ANSWER, "cost": [{"amount": "1"}]}, by="A")
        self.assertEqual(error.exception.field, "cost[0].amount")
        values = {**ANSWER, "cost": [{"amount": 1}]}
        item.submit(token, values, by="A")
        self.assertFalse(item.state["findings"])
        with self.assertRaises(InvalidRequest):
            item.propose({"objective": "补充", "materials": ["R1"]})
        review = item.claim()["works"][0]
        self.assertEqual(review["details"]["target"], "R1")
        item.submit(review["claim"], {"verdict": "pass", "basis": "来源一致"}, by="B")
        item = self.runtime.open(item.id)
        self.assertEqual(item.context("R1")["result"]["values"], values)
        item.propose({"kind": "research", "objective": "交叉核验", "materials": ["R1"]})
        item.advance()
        second = item.claim()["works"][0]
        self.assertEqual(second["materials"], ["R1"])
        item.submit(second["claim"], ANSWER)
        item.propose({"kind": "brief", "objective": "综合"})
        item.advance()
        token = item.claim()["works"][0]["claim"]
        item.submit(token, {"report": "结论", "references": ["R1", "R3"], "basis": "已交叉验证"})
        self.assertTrue(item.advance()["completed"])
