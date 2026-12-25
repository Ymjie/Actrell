import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

from trellis import ExecutionOptions, InvalidState, Runtime


ISOLATED = ["independent_context", "isolated"]
MANAGED = ["independent_context", "managed"]


def receipt(member, conclusion, number=1, capabilities=ISOLATED):
    return {
        "round": number, "participant": member, "session": f"{number}-{member}",
        "capabilities": capabilities, "result": {"conclusion": conclusion, "basis": "已复算"},
    }


class ConsensusTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.runtime = Runtime(tmp.name)
        self.instance = self.runtime.activate("independent-consensus", {
            "question": "核对金额", "materials": ["原件"], "private": {"A": ["甲材料"], "B": ["乙材料"]},
        })

    def run_action(self, name, **params):
        return self.instance.execute(name, params)["result"]

    def test_wait_for_capabilities_and_publish_together(self):
        plan = self.run_action("round_plan", capabilities=["isolated"])
        self.assertEqual(plan["missing"], ["independent_context"])
        self.assertEqual(plan["assignments"], [])
        with self.assertRaisesRegex(ValueError, "missing capabilities"):
            self.run_action("submit", **receipt("A", "13", capabilities=MANAGED))
        self.assertEqual(self.instance.context()["revision"], 1)
        plan = self.run_action("round_plan", capabilities=ISOLATED)
        self.assertEqual(plan["requirements"]["preferred"], ["parallel"])
        for entry in plan["assignments"]:
            expected = "甲材料" if entry["participant"] == "A" else "乙材料"
            self.assertEqual(entry["inputs"], {"private": [expected], "shared": ["原件"], "published": []})
        first = receipt("A", "13")
        key = ExecutionOptions(request_id="submit-a")
        self.instance.execute("submit", first, options=key)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_action("submit", **first)
        with self.assertRaisesRegex(ValueError, "session"):
            self.run_action("submit", **{**receipt("B", "13"), "session": first["session"]})
        self.assertNotIn("publish", self.instance.describe()["actions"])
        with self.assertRaises(InvalidState):
            self.run_action("publish", round=1)
        self.instance = Runtime(self.root).open(self.instance.id)
        remaining = self.run_action("round_plan", capabilities=ISOLATED)["assignments"]
        self.assertEqual([item["participant"] for item in remaining], ["B"])
        self.assertNotIn("13", json.dumps(remaining))
        self.assertNotIn("13", json.dumps(self.instance.context()["context"]))
        self.run_action("submit", **receipt("B", "13"))
        self.assertEqual(self.run_action("published"), [])
        self.assertEqual(self.instance.context()["context"]["status"], "ready")
        final = self.run_action("publish", round=1)
        self.assertEqual((final["status"], final["consensus"]), ("complete", "13"))
        self.assertEqual(self.run_action("published")[0]["results"]["A"], first["result"])
        self.assertTrue(self.instance.execute("submit", first, options=key)["reused"])
        self.assertEqual(set(self.instance.describe()["actions"]), {"published", "report_violation"})

    def test_disagreement_routes_and_late_violation(self):
        for number, mode, capabilities in [(1, "isolated", ISOLATED), (2, "managed", MANAGED), (3, "open", [])]:
            plan = self.run_action("round_plan", capabilities=capabilities)
            self.assertEqual(plan["requirements"]["communication"], mode)
            for item in plan["assignments"]:
                self.assertEqual(len(item["inputs"]["published"]), number - 1)
                self.assertEqual("private" in item["inputs"], mode != "open")
            self.run_action("submit", **receipt("A", "13", number, capabilities))
            self.run_action("submit", **receipt("B", "14", number, capabilities))
            result = self.run_action("publish", round=number)
        self.assertEqual((result["status"], result["consensus"]), ("complete", None))
        self.assertEqual(len(self.run_action("published")), 3)
        with self.assertRaises(ValueError):
            self.run_action("report_violation", round=3, reason="open")
        restarted = self.run_action("report_violation", round=2, reason="越过指定渠道")
        self.assertEqual((restarted["round"], restarted["phase"]), (4, "discussion"))
        self.assertEqual(len(self.run_action("published")), 1)
        with self.assertRaisesRegex(ValueError, "stale"):
            self.run_action("submit", **receipt("A", "13", 2, MANAGED))
        with self.assertRaisesRegex(ValueError, "session"):
            self.run_action("submit", **{**receipt("A", "13", 4, MANAGED), "session": "2-A"})
        for member in ("A", "B"):
            self.run_action("submit", **receipt(member, "14", 4, MANAGED))
        self.assertEqual(self.run_action("publish", round=4)["consensus"], "14")
        self.run_action("report_violation", round=1, reason="首轮已泄露")
        self.assertIsNone(self.instance.context()["context"]["consensus"])
        self.assertEqual(self.run_action("published"), [])

    def test_concurrent_submit_and_reopen_before_release(self):
        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(self.run_action, "submit", **receipt(member, "13")) for member in "AB"]
            for future in futures:
                future.result()
        report = {"round": 1, "reason": "直接通信"}
        self.run_action("report_violation", **report)
        with self.assertRaises(ValueError):
            self.run_action("report_violation", **report)
        with self.assertRaises(InvalidState):
            self.run_action("publish", round=1)
        for member in "AB":
            self.run_action("submit", **receipt(member, "14", 2))
        with self.assertRaisesRegex(ValueError, "stale"):
            self.run_action("publish", round=1)
        self.run_action("publish", round=2)
        self.assertEqual([row["round"] for row in self.run_action("published")], [2])

    def test_invalid_recipients_and_results(self):
        for settings in [{"participants": {}}, {"participants": {"X": "a", " X": "b"}},
                         {"private": {"unknown": ["X"]}}]:
            with self.assertRaises(ValueError):
                self.runtime.activate("independent-consensus", {"question": "test", **settings})
        params = receipt("A", "13")
        for bad in [{"participant": "C"}, {"session": " "}, {"result": {"conclusion": "13"}},
                    {"result": {"conclusion": "13", "basis": "", "extra": "x"}}]:
            with self.assertRaises(ValueError):
                self.run_action("submit", **{**params, **bad})
        self.assertEqual(self.instance.context()["revision"], 1)
