import unittest
from tempfile import TemporaryDirectory

from trellis import RevisionConflict, Runtime
from trellis.collaboration import (
    Communication, CommunicationViolation, Execution, Participants, Receipt, Workspace, run_round,
)


class SimulatedHost:
    """Scripted answers for testing dispatch and failure handling without starting workers."""

    def __init__(self, *answers):
        self.answers = iter(answers)
        self.calls = []
        self.capabilities = ["independent_context", "isolated", "managed"]

    def run(self, *, key, requirements, assignment):
        self.calls.append((key, requirements["communication"], assignment))
        answer = next(self.answers)
        if isinstance(answer, Exception):
            raise answer
        session = f"mock-{key[1]}-{key[2]}"
        return Receipt(session, requirements["required"], {"conclusion": answer, "basis": "模拟结果"})


class RoundHostTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.runtime = Runtime(tmp.name, config={"storage": {"backend": "sqlite"}})
        self.instance = self.runtime.activate("independent-consensus", {
            "question": "核对总数", "participants": {"甲": "复算", "乙": "查验"},
            "private": {"甲": ["甲的材料"], "乙": ["乙的材料"]},
        })

    def test_partial_failure_resume_and_controlled_discussion(self):
        host = SimulatedHost("10", TimeoutError(), "12", "12", "12")
        with self.assertRaises(TimeoutError):
            run_round(self.instance, host)
        reopened = Runtime(self.root).open(self.instance.id)
        self.assertEqual(reopened.context()["context"]["pending"], ["乙"])
        self.assertEqual(reopened.execute("published")["result"], [])
        self.assertEqual(run_round(reopened, host)["phase"], "discussion")
        self.assertEqual(run_round(reopened, host)["consensus"], "12")
        self.assertEqual(host.calls[1], host.calls[2])
        self.assertEqual(host.calls[1][0], (self.instance.id, 1, "乙"))
        for key, mode, assignment in host.calls:
            member = key[2]
            self.assertEqual(set(assignment), {"participant", "role", "task", "phase", "inputs", "instructions"})
            self.assertEqual(assignment["participant"], member)
            self.assertEqual(assignment["inputs"]["private"], [member + "的材料"])
            history = assignment["inputs"]["published"]
            if mode == "isolated":
                self.assertEqual(history, [])
            else:
                self.assertEqual(mode, "managed")
                self.assertEqual(history[0]["results"]["甲"]["conclusion"], "10")
        self.assertEqual(len(host.calls), 5)

    def test_no_dispatch_without_capabilities_and_recheck_receipts(self):
        host = SimulatedHost()
        host.capabilities = []
        result = run_round(self.instance, host)
        self.assertEqual(result["missing"], ["independent_context", "isolated"])
        self.assertEqual(host.calls, [])
        host.capabilities = result["missing"]
        host.run = lambda **kwargs: Receipt("worker", [], {"conclusion": "12", "basis": "ok"})
        with self.assertRaisesRegex(ValueError, "missing capabilities"):
            run_round(self.instance, host)
        self.assertEqual(self.instance.context()["revision"], 1)

    def test_host_violation_discards_partial_round(self):
        host = SimulatedHost("10", CommunicationViolation("共享目录可见"), "12", "12")
        restart = run_round(self.instance, host)
        self.assertEqual(restart["violation"], "共享目录可见")
        self.assertEqual(restart["pending"], ["甲", "乙"])
        self.assertEqual(self.instance.state["rounds"][0]["status"], "invalid")
        self.assertEqual(run_round(self.instance, host)["consensus"], "12")
        self.assertEqual([r["round"] for r in self.instance.execute("published")["result"]], [2])

    def test_resume_after_both_receipts_and_before_publication(self):
        host = SimulatedHost()
        for member in ("甲", "乙"):
            self.instance.execute("submit", {
                "round": 1, "participant": member, "session": member, "capabilities": host.capabilities,
                "result": {"conclusion": "12", "basis": "复算"},
            })
        self.assertEqual(run_round(Runtime(self.root).open(self.instance.id), host)["consensus"], "12")
        self.assertEqual(host.calls, [])

    def test_stale_dispatch_cannot_commit_or_publish(self):
        host = SimulatedHost()

        def reset(**kwargs):
            self.instance.execute("report_violation", {"round": 1, "reason": "直接消息"})
            return Receipt("old", host.capabilities, {"conclusion": "12", "basis": "ok"})

        host.run = reset
        with self.assertRaises(RevisionConflict):
            run_round(self.instance, host)
        self.assertEqual(self.instance.context()["context"]["pending"], ["甲", "乙"])

    def test_reusable_components_and_directed_inputs(self):
        members = Participants({"A": "author", "B": "reader", "C": "reader"})
        workspace = Workspace(["source"], {"C": ["draft"]})
        policy = Communication("managed", required=("offline",), preferred=("parallel",))
        receipts = {}
        work = Execution(7, members, policy, receipts)
        caps = ["managed", "independent_context"]
        self.assertEqual(work.plan(caps, lambda _: self.fail())["missing"], ["offline"])
        caps.append("offline")
        work.submit(7, "A", "session-a", caps, {"message": "check"})

        def assign(member):
            messages = [receipts["A"]["result"]] if member == "B" else []
            return {"inputs": workspace.inputs(member, messages)}

        b, c = work.plan(caps, assign)["assignments"]
        self.assertEqual(b["inputs"]["published"], [{"message": "check"}])
        self.assertEqual(b["inputs"]["private"], [])
        self.assertEqual(c["inputs"]["published"], [])
        self.assertEqual(c["inputs"]["private"], ["draft"])
        with self.assertRaises(ValueError):
            Communication("unknown")
