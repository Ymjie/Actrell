"""End-to-end contracts of the bundled API 5 architectures."""

import json
from unittest.mock import patch

from cli_fixture import ProjectCase


class Builtin(ProjectCase):
    def setUp(self):
        super().setUp()
        self.configure(architectures="empty", default_architecture="solo")

    def test_static_solo_never_loads_a_driver_or_projects_facts(self):
        with (
            patch("trellis.core.policy.kernel_view", side_effect=AssertionError),
            patch("trellis.cli.drivers.load_driver", side_effect=AssertionError),
        ):
            self.assertEqual(self.start("solo")["acceptance"], ["merge"])
            self.assertNotIn("delegate", self.step("context", "--brief")["actions"])
            self.sources()
            self.publish_batch(["one", "two", "three", "four"])
            self.assertFalse(self.step("finish", "--check", "--deliver", "one@1", expected=1)["ready"])
            self.evidence("one@1")
            self.assertEqual(self.step("finish", "--deliver", "one@1")["status"], "complete")
            self.assertEqual(self.start("solo", "--criterion", "explicit")["acceptance"], ["explicit"])

    def test_missing_item_and_rework_by_new_actor(self):
        names = [f"table{i}" for i in range(13)]
        refs = [name + "@1" for name in names]
        self.start(
            "delegated-work", "--require", "independent-review", *[v for name in names for v in ("--expect", name)]
        )
        self.sources()
        first = self.delegate("--input", "a@1", "--output-dir", "first")
        self.publish_batch(names, actor=first)
        self.handoff(first, *refs)
        self.evidence(*refs)
        review = self.delegate(*[v for r in refs for v in ("--input", r)], role="reviewer", bind=False)
        self.step("bind", "--assignment", review, "--session-id", "session-" + first, expected=2)
        self.step("bind", "--assignment", review, "--session-id", "session-" + review)
        self.step(
            "--as",
            review,
            "coord",
            "review",
            "--basis",
            "checked",
            "--verdict",
            "pass",
            *[v for r in refs[1:-1] for v in ("--ref", r)],
        )
        self.step("--as", review, "coord", "review", "--ref", refs[0], "--verdict", "fail", "--basis", "bad version")
        self.handoff(review)
        selected = [v for ref in refs for v in ("--deliver", ref)]
        self.assertIn("table12", str(self.step("finish", "--check", *selected[:-2], expected=1)["gaps"]))
        gaps = self.step("finish", "--check", *selected, expected=1)["gaps"]
        self.assertIn("current passing conclusions for ['table0@1', 'table12@1']", str(gaps))
        second = self.delegate("--input", "a@1", "--output-dir", "second", "--supersede", "table0@1")
        self.publish("table1", ("a@1",), actor=second, expected=2)
        self.publish("table0", ("a@1",), actor=second)
        self.handoff(second, "table0@2")
        items = self.step("artifacts", "--detail", "--ref", "table0@1", "--ref", "table0@2")["artifacts"]
        self.assertEqual(items["table0@1"]["actor"], first)
        self.assertEqual(items["table0@2"]["actor"], second)
        self.assertEqual(items["table0@2"]["previous"], "table0@1")
        refs[0] = "table0@2"
        selected[1] = "table0@2"
        self.evidence(*refs)
        self.assertIn("table0@2", str(self.step("finish", "--check", *selected, expected=1)["gaps"]))
        last = self.delegate("--input", "table0@2", "--input", "table12@1", role="reviewer")
        self.step(
            "--as",
            last,
            "coord",
            "review",
            "--ref",
            "table0@2",
            "--ref",
            "table12@1",
            "--basis",
            "checked",
            "--verdict",
            "pass",
        )
        self.handoff(last)
        self.step("finish", *selected)

    def test_review_of_an_exact_evidence_id_in_a_batch(self):
        self.start("delegated-work", "--require", "independent-review")
        self.sources()
        writer = self.delegate("--input", "a@1")
        self.handoff(writer)
        data = [{"criterion": "merge", "basis": value, "refs": ["a@1"]} for value in ("first", "second")]
        first, second = self.step("evidence", "--batch", "-", "--request-id", "same",
                                  stdin=json.dumps(data))["results"]
        self.assertEqual(first["revision"], second["revision"])
        reviewer = self.delegate("--input", "a@1", role="reviewer")
        command = ["--as", reviewer, "coord", "review", "--criterion", "merge", "--basis", "checked",
                   "--verdict", "pass", "--evidence-id"]
        self.step(*command, first["evidence_id"], expected=2)
        self.step(*command, second["evidence_id"])
        self.handoff(reviewer)
        result = self.step("finish")
        self.assertEqual(result["acceptance_evidence"], [second["evidence_id"]])
        self.assertEqual(set(result["acceptance_receipts"]), {writer, reviewer})

    def test_original_first_implementation_and_reviewer(self):
        self.start("delegated-work", "--require", "original-first")
        self.sources()
        writer = self.delegate("--input", "a@1", "--output-dir", "files")
        self.publish("table", ("a@1",), actor=writer)
        self.handoff(writer, "table@1")
        self.evidence("table@1")
        reviewer = self.delegate("--input", "a@1", role="reviewer")
        grant = ["coord", "grant-input", "--assignment", reviewer, "--input", "table@1"]
        self.step(*grant, expected=2)
        self.step("--as", reviewer, "coord", "baseline", "--basis", "computed independently")
        self.step(*grant, "--request-id", "release")
        self.assertTrue(self.step(*grant, "--request-id", "release")["reused"])
        self.step("--as", reviewer, "coord", "review", "--ref", "table@1", "--verdict", "pass", "--basis", "agrees")
        self.handoff(reviewer)
        self.assertTrue(self.step("finish", "--deliver", "table@1")["ready"])
