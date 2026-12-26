import unittest
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

from actrell import InvalidRequest, InvalidState, Runtime


def answer(value):
    return {"conclusion": value, "basis": "已复算"}


class IndependentAnalysisTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runtime = Runtime(tmp.name)
        self.item = self.runtime.activate("independent-analysis", {
            "question": "核对金额", "materials": ["原件"], "private": {"A": ["甲材料"], "B": ["乙材料"]}})
        self.item.advance()

    def test_private_assignments_and_simultaneous_publication(self):
        item = self.item
        left, right = item.claim()["works"]
        for work, material in ((left, "甲材料"), (right, "乙材料")):
            self.assertEqual(work["details"]["inputs"], {"shared": ["原件"], "private": [material], "published": []})
            self.assertNotIn("round", work["forms"]["answer"]["fields"])
        item.submit(left["claim"], {**answer("13"), "session": "one"})
        item = self.runtime.open(item.id)
        self.assertFalse(item.advance()["completed"])
        self.assertEqual(item.context("published")["value"], [])
        self.assertEqual(item.context()["recent"], [])
        with self.assertRaises(InvalidRequest):
            item.context("R1")
        with self.assertRaisesRegex(ValueError, "session"):
            item.submit(right["claim"], {**answer("13"), "session": "one"})
        item.submit(right["claim"], answer("13"))
        self.assertEqual(item.advance()["result"]["consensus"], "13")
        with self.assertRaises(InvalidState):
            item.propose({"objective": "late", "inputs": {"round": 1}})

    def test_disagreement_and_violation(self):
        item = self.item
        for phase in ("discussion", "deliberation"):
            a, b = item.claim()["works"]
            item.submit(a["claim"], answer("13"))
            item.submit(b["claim"], answer("14"))
            self.assertEqual(item.advance()["context"]["phase"], phase)
        old = item.claim()["works"][0]
        self.assertNotIn("private", old["details"]["inputs"])
        item.propose({"objective": "违规", "inputs": {"round": 2}})
        item.advance()
        item.submit(item.claim()["works"][0]["claim"], {"reason": "提前交流"})
        self.assertEqual(item.advance()["context"]["round"], 4)
        self.assertEqual(len(item.context("published")["value"]), 1)
        with self.assertRaises(InvalidState):
            item.submit(old["claim"], answer("13"))

    def test_concurrent_submit_and_reopen_before_release(self):
        item = self.item
        with ThreadPoolExecutor(2) as pool:
            tickets = item.claim()["works"]
            list(pool.map(lambda w: item.submit(w["claim"], answer("13")), tickets))
        item.propose({"objective": "纠正", "inputs": {"round": 1}})
        item.advance()
        item.submit(item.claim()["works"][0]["claim"], {"reason": "违规"})
        self.assertEqual(item.advance()["context"]["round"], 2)
        for w in item.claim()["works"]:
            item.submit(w["claim"], answer("14"))
        self.assertEqual(item.advance()["result"]["consensus"], "14")

    def test_invalid_recipients_and_results(self):
        for settings in [{"participants": {}}, {"participants": {"X": "a", " X": "b"}},
                         {"private": {"unknown": ["X"]}}]:
            with self.assertRaises(ValueError):
                self.runtime.activate("independent-analysis", {"question": "test", **settings})
        token = self.item.claim()["works"][0]["claim"]
        with self.assertRaises(InvalidRequest):
            self.item.submit(token, {**answer("14"), "round": 3})
        for bad in [{"session": " "}, {"conclusion": " "}, {"basis": ""}]:
            with self.assertRaises(ValueError):
                self.item.submit(token, {**answer("14"), **bad})
