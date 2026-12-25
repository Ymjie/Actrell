import unittest
from tempfile import TemporaryDirectory

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime


class BallotAndAcceptanceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runtime = Runtime(tmp.name)

    def test_ballot_replacement_quorum_and_closed_replay(self):
        poll = self.runtime.activate("quorum-vote", {"choices": ["A", "B"], "quorum": 2})
        self.assertEqual(set(poll.describe()["actions"]), {"cast", "tally"})
        with self.assertRaises(InvalidState):
            poll.execute("close")
        poll.execute("cast", {"voter": "A", "choice": "A"})
        poll.execute("cast", {"voter": "A", "choice": "B"})
        self.assertEqual(poll.context()["context"]["total"], 1)
        poll.execute("cast", {"voter": "B", "choice": "B"})
        options = ExecutionOptions(request_id="seal")
        self.assertEqual(poll.execute("close", options=options)["result"]["counts"], {"A": 0, "B": 2})
        self.assertTrue(poll.execute("close", options=options)["reused"])
        self.assertEqual(set(poll.describe()["actions"]), {"tally"})
        with self.assertRaises(InvalidState):
            poll.describe("cast")
        with self.assertRaises(InvalidState):
            poll.execute("cast", {"voter": "A", "choice": "A"})
        self.assertTrue(self.runtime.open(poll.id).execute("tally")["result"]["closed"])

    def test_failed_activation_is_invisible(self):
        with self.assertRaises(InvalidRequest):
            self.runtime.activate("quorum-vote", {"choices": ["A", 2]})
        with self.assertRaises(ValueError):
            self.runtime.activate("quorum-vote", {"choices": ["A", "A"]})
        self.assertEqual(self.runtime.instances(), [])

    def test_ballot_example_uses_instance_choices(self):
        poll = self.runtime.activate("quorum-vote", {"choices": ["赞成", "反对"]})
        sample = poll.describe("cast")["examples"][0]
        self.assertEqual(poll.execute("cast", sample)["result"]["choice"], "赞成")

    def test_text_and_lifecycle(self):
        work = self.runtime.activate("goal-acceptance", {"outcome": "核对"})
        work.execute("note", {"text": "检查"})
        work.execute("decide", {"reason": "复查"})
        work.execute("block", {"reason": "等待"})
        with self.assertRaises(InvalidState):
            work.execute("finish", {"basis": "一致"})
        work.execute("resume")
        self.assertEqual(len(work.execute("status")["result"]["history"]), 4)
        with self.assertRaises(ValueError):
            work.execute("finish")
        work.execute("finish", {"basis": "一致"})
        self.assertEqual(work.state["status"], "complete")
        self.assertEqual(work.execute("context")["result"], work.context()["context"])
        self.assertTrue(all(spec["read_only"] for spec in work.describe()["actions"].values()))
        other = self.runtime.activate("goal-acceptance", {"outcome": "cancel"})
        other.execute("cancel", {"reason": "cancelled"})
        self.assertEqual(other.state["status"], "cancelled")

    def test_versions_and_evidence(self):
        work = self.runtime.activate("goal-acceptance", {"outcome": "核对订单", "criteria": ["数量", "金额"],
                                             "expected": ["report"]})
        call = work.execute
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
