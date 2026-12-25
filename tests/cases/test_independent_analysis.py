import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

from actrell import ExecutionOptions, InvalidState, Runtime


def answer(member, conclusion, number=1):
    return {
        "round": number, "participant": member, "session": f"{number}-{member}",
        "conclusion": conclusion, "basis": "已复算",
    }


class IndependentAnalysisTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.runtime = Runtime(tmp.name)
        self.instance = self.runtime.activate("independent-analysis", {
            "question": "核对金额", "materials": ["原件"], "private": {"A": ["甲材料"], "B": ["乙材料"]},
        })

    def run_action(self, name, **params):
        return self.instance.execute(name, params)["result"]

    def test_private_assignments_and_simultaneous_publication(self):
        self.assertEqual(self.instance.describe("round_plan")["params"], {})
        plan = self.run_action("round_plan")
        for entry in plan["assignments"]:
            expected = "甲材料" if entry["participant"] == "A" else "乙材料"
            self.assertEqual(entry["inputs"], {"private": [expected], "shared": ["原件"], "published": []})
            self.assertIn("实例存储", entry["instructions"])
            self.assertIn("文件", entry["instructions"])
        first = answer("A", "13")
        self.assertEqual(self.instance.describe("submit")["examples"][0]["participant"], "A")
        key = ExecutionOptions(request_id="submit-a")
        self.instance.execute("submit", first, options=key)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_action("submit", **{**first, "session": "another"})
        with self.assertRaisesRegex(ValueError, "session"):
            self.run_action("submit", **{**answer("B", "13"), "session": first["session"]})
        self.assertNotIn("publish", self.instance.describe()["actions"])
        with self.assertRaises(InvalidState):
            self.run_action("publish", round=1)
        self.instance = Runtime(self.root).open(self.instance.id)
        self.assertEqual(self.instance.describe("submit")["examples"][0]["participant"], "B")
        remaining = self.run_action("round_plan")["assignments"]
        self.assertEqual([item["participant"] for item in remaining], ["B"])
        self.assertNotIn("13", json.dumps(remaining))
        self.assertNotIn("13", json.dumps(self.instance.context()["context"]))
        self.run_action("submit", **answer("B", "13"))
        self.assertEqual(self.run_action("published"), [])
        summary = self.instance.context()["context"]
        self.assertEqual(summary["status"], "ready")
        self.assertIn("publish", summary["collaboration"]["instructions"][0])
        self.assertNotIn("round_plan", self.instance.describe()["actions"])
        self.assertEqual(self.instance.describe("publish")["examples"], [{"round": 1}])
        final = self.run_action("publish", round=1)
        self.assertEqual((final["status"], final["consensus"]), ("complete", "13"))
        self.assertEqual(self.run_action("published")[0]["results"]["A"], {"conclusion": "13", "basis": "已复算"})
        self.assertTrue(self.instance.execute("submit", first, options=key)["reused"])
        self.assertEqual(set(self.instance.describe()["actions"]), {"published", "report_violation"})

    def test_disagreement_routes_and_late_violation(self):
        for number, mode in enumerate(("isolated", "managed", "open"), 1):
            plan = self.run_action("round_plan")
            self.assertEqual(self.instance.context()["context"]["collaboration"]["communication"], mode)
            for item in plan["assignments"]:
                self.assertEqual(len(item["inputs"]["published"]), number - 1)
                self.assertEqual("private" in item["inputs"], mode != "open")
            self.run_action("submit", **answer("A", "13", number))
            self.run_action("submit", **answer("B", "14", number))
            result = self.run_action("publish", round=number)
        self.assertEqual((result["status"], result["consensus"]), ("complete", None))
        self.assertEqual(len(self.run_action("published")), 3)
        with self.assertRaises(ValueError):
            self.run_action("report_violation", round=3, reason="open")
        restarted = self.run_action("report_violation", round=2, reason="越过指定渠道")
        self.assertEqual((restarted["round"], restarted["phase"]), (4, "discussion"))
        self.assertEqual(self.instance.describe("submit")["examples"][0]["round"], 4)
        self.assertEqual(len(self.run_action("published")), 1)
        with self.assertRaisesRegex(ValueError, "stale"):
            self.run_action("submit", **answer("A", "13", 2))
        with self.assertRaisesRegex(ValueError, "session"):
            self.run_action("submit", **{**answer("A", "13", 4), "session": "2-A"})
        for member in ("A", "B"):
            self.run_action("submit", **answer(member, "14", 4))
        self.assertEqual(self.run_action("publish", round=4)["consensus"], "14")
        self.run_action("report_violation", round=1, reason="首轮已泄露")
        self.assertIsNone(self.instance.context()["context"]["consensus"])
        self.assertEqual(self.run_action("published"), [])

    def test_concurrent_submit_and_reopen_before_release(self):
        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(self.run_action, "submit", **answer(member, "13")) for member in "AB"]
            for future in futures:
                future.result()
        report = {"round": 1, "reason": "直接通信"}
        self.run_action("report_violation", **report)
        with self.assertRaises(ValueError):
            self.run_action("report_violation", **report)
        with self.assertRaises(InvalidState):
            self.run_action("publish", round=1)
        for member in "AB":
            self.run_action("submit", **answer(member, "14", 2))
        with self.assertRaisesRegex(ValueError, "stale"):
            self.run_action("publish", round=1)
        self.run_action("publish", round=2)
        self.assertEqual([row["round"] for row in self.run_action("published")], [2])

    def test_invalid_recipients_and_results(self):
        for settings in [{"participants": {}}, {"participants": {"X": "a", " X": "b"}},
                         {"private": {"unknown": ["X"]}}]:
            with self.assertRaises(ValueError):
                self.runtime.activate("independent-analysis", {"question": "test", **settings})
        params = answer("A", "13")
        for bad in [{"participant": "C"}, {"session": " "}, {"conclusion": " "}, {"basis": ""}]:
            with self.assertRaises(ValueError):
                self.run_action("submit", **{**params, **bad})
        self.assertEqual(self.instance.context()["revision"], 1)
