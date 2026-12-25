import unittest
from tempfile import TemporaryDirectory

from trellis import ExecutionOptions, InvalidRequest, InvalidState, Runtime


class VoteAndSolo(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runtime = Runtime(tmp.name)

    def test_vote_replacement_quorum_and_closed_replay(self):
        vote = self.runtime.activate("quorum-vote", {"choices": ["A", "B"], "quorum": 2})
        self.assertEqual(set(vote.describe()["actions"]), {"cast", "tally"})
        with self.assertRaises(InvalidState):
            vote.execute("close")
        vote.execute("cast", {"voter": "A", "choice": "A"})
        vote.execute("cast", {"voter": "A", "choice": "B"})
        self.assertEqual(vote.context()["context"]["total"], 1)
        vote.execute("cast", {"voter": "B", "choice": "B"})
        options = ExecutionOptions(request_id="seal")
        self.assertEqual(vote.execute("close", options=options)["result"]["counts"], {"A": 0, "B": 2})
        self.assertTrue(vote.execute("close", options=options)["reused"])
        self.assertEqual(set(vote.describe()["actions"]), {"tally"})
        with self.assertRaises(InvalidState):
            vote.describe("cast")
        with self.assertRaises(InvalidState):
            vote.execute("cast", {"voter": "A", "choice": "A"})
        self.assertTrue(self.runtime.open(vote.id).execute("tally")["result"]["closed"])

    def test_failed_activation_is_invisible(self):
        with self.assertRaises(InvalidRequest):
            self.runtime.activate("quorum-vote", {"choices": ["A", 2]})
        with self.assertRaises(ValueError):
            self.runtime.activate("quorum-vote", {"choices": ["A", "A"]})
        self.assertEqual(self.runtime.instances(), [])

    def test_vote_example_uses_instance_choices(self):
        poll = self.runtime.activate("quorum-vote", {"choices": ["赞成", "反对"]})
        sample = poll.describe("cast")["examples"][0]
        self.assertEqual(poll.execute("cast", sample)["result"]["choice"], "赞成")

    def test_text_and_lifecycle(self):
        solo = self.runtime.activate("goal-acceptance", {"outcome": "核对"})
        solo.execute("note", {"text": "检查"})
        solo.execute("decide", {"reason": "复查"})
        solo.execute("block", {"reason": "等待"})
        with self.assertRaises(InvalidState):
            solo.execute("finish", {"basis": "一致"})
        solo.execute("resume")
        self.assertEqual(len(solo.execute("status")["result"]["history"]), 4)
        with self.assertRaises(ValueError):
            solo.execute("finish")
        solo.execute("finish", {"basis": "一致"})
        self.assertEqual(solo.state["status"], "complete")
        self.assertEqual(solo.execute("context")["result"], solo.context()["context"])
        self.assertTrue(all(spec["read_only"] for spec in solo.describe()["actions"].values()))
        other = self.runtime.activate("goal-acceptance", {"outcome": "cancel"})
        other.execute("cancel", {"reason": "cancelled"})
        self.assertEqual(other.state["status"], "cancelled")

    def test_versions_and_evidence(self):
        solo = self.runtime.activate("goal-acceptance", {"outcome": "核对订单", "criteria": ["数量", "金额"],
                                             "expected": ["report"]})
        call = solo.execute
        call("publish", {"name": "raw", "ref": "remote://orders"})
        call("publish", {"name": "report", "ref": "a.xlsx", "sources": ["raw@1"]})
        call("evidence", {"basis": "3", "criterion": "数量", "versions": ["report@1"]})
        call("evidence", {"basis": "10", "criterion": "金额"})
        self.assertEqual(call("finish", options=ExecutionOptions(check=True))["result"]["versions"], ["report@1"])
        call("publish", {"name": "raw", "ref": "remote://orders_v2"})
        with self.assertRaisesRegex(ValueError, "outdated"):
            call("finish")
        call("publish", {"name": "report", "ref": "b.xlsx", "sources": ["raw@2"]})
        with self.assertRaisesRegex(ValueError, "outdated"):
            call("finish")
        call("evidence", {"basis": "4", "criterion": "数量", "versions": ["report@2"]})
        self.assertEqual(call("finish")["result"]["versions"], ["report@2"])
        self.assertEqual(len(call("artifacts", {"name": "report"})["result"]), 2)
