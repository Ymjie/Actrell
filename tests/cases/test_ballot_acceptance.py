import unittest
from tempfile import TemporaryDirectory

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime


def take(item):
    item.advance()
    return item.claim()["works"][0]


class BallotAndAcceptanceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runtime = Runtime(tmp.name)

    def test_ballot_replacement_quorum_and_closed_replay(self):
        poll = self.runtime.activate("quorum-vote", {"choices": ["A", "B"], "quorum": 2})
        first = take(poll)
        self.assertEqual(first["forms"]["vote"]["fields"]["choice"]["enum"], ["A", "B"])
        self.assertNotIn("close", first["forms"])
        poll.submit(first["claim"], {"voter": "A", "choice": "A"})
        poll.submit(take(poll)["claim"], {"voter": "A", "choice": "B"})
        self.assertEqual(poll.context()["context"]["total"], 1)
        poll.submit(take(poll)["claim"], {"voter": "B", "choice": "B"})
        options = ExecutionOptions(request_id="seal")
        token = take(poll)["claim"]
        poll.submit(token, form="close", options=options)
        self.assertEqual(poll.advance()["result"]["counts"], {"A": 0, "B": 2})
        self.assertTrue(poll.submit(token, form="close", options=options)["reused"])
        with self.assertRaises(InvalidState):
            poll.claim()
        self.assertTrue(self.runtime.open(poll.id).context("tally")["value"]["closed"])

    def test_failed_activation_is_invisible(self):
        with self.assertRaises(InvalidRequest):
            self.runtime.activate("quorum-vote", {"choices": ["A", 2]})
        with self.assertRaises(ValueError):
            self.runtime.activate("quorum-vote", {"choices": ["A", "A"]})
        self.assertEqual(self.runtime.instances(), [])

    def test_text_and_lifecycle(self):
        item = self.runtime.activate("goal-acceptance", {"outcome": "核对"})
        for form, data in [("note", {"text": "检查"}), ("decide", {"reason": "复查"}), ("block", {"reason": "等待"})]:
            item.submit(take(item)["claim"], data, form=form)
        paused = take(item)
        self.assertEqual(set(paused["forms"]), {"resume", "cancel"})
        item.submit(paused["claim"], form="resume")
        self.assertEqual(len(item.context("history")["value"]["history"]), 4)
        token = take(item)["claim"]
        with self.assertRaises(ValueError):
            item.submit(token, form="finish")
        item.submit(token, {"basis": "一致"}, form="finish")
        self.assertTrue(item.advance()["completed"])
        other = self.runtime.activate("goal-acceptance", {"outcome": "cancel"})
        other.submit(take(other)["claim"], {"reason": "cancelled"}, form="cancel")
        self.assertFalse(other.advance()["completed"])

    def test_versions_and_evidence(self):
        work = self.runtime.activate("goal-acceptance", {"outcome": "核对订单", "criteria": ["数量", "金额"],
                                             "expected": ["report"]})
        def call(form, data=None, **kw):
            work.advance()
            ticket = work.context()["active"][0]
            if ticket["status"] == "ready":
                work.claim()
            token = work.context(ticket["work_id"])["work"]["claim"]
            return work.submit(token, data, form=form, **kw)
        call("publish", {"name": "raw", "ref": "remote://orders"})
        call("publish", {"name": "report", "ref": "a.xlsx", "sources": ["raw@1"]})
        call("evidence", {"basis": "3", "criterion": "数量", "versions": ["report@1"]})
        call("evidence", {"basis": "10", "criterion": "金额"})
        self.assertEqual(call("finish", options=ExecutionOptions(check=True))["output"]["versions"], ["report@1"])
        call("publish", {"name": "raw", "ref": "remote://orders_v2"})
        with self.assertRaisesRegex(ValueError, "outdated"):
            call("finish")
        call("publish", {"name": "report", "ref": "b.xlsx", "sources": ["raw@2"]})
        with self.assertRaisesRegex(ValueError, "outdated"):
            call("finish")
        call("evidence", {"basis": "4", "criterion": "数量", "versions": ["report@2"]})
        self.assertEqual(call("finish")["output"]["versions"], ["report@2"])
        self.assertEqual(len([a for a in work.context("artifacts")["value"] if a["name"] == "report"]), 2)
