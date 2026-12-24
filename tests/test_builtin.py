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
            patch("trellis.capabilities.policy.kernel_view", side_effect=AssertionError),
            patch("trellis.catalog.drivers.load_driver", side_effect=AssertionError),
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

    def test_independent_judgment_review_tracks_the_evidence_id(self):
        self.start("shared-work", "--require", "independent-review")
        self.sources()
        evidence = self.evidence("a@1")["evidence"]
        reviewer = self.delegate("--input", "a@1", role="reviewer")
        review = ["coord", "review", "--criterion", "merge", "--basis", "independently checked", "--verdict", "pass"]
        self.step("--as", reviewer, *review, "--evidence-id", "1", expected=2)
        self.step("--as", reviewer, *review, "--evidence-id", str(evidence["evidence_id"]))
        self.handoff(reviewer)
        self.assertTrue(self.step("finish", "--check")["ready"])

        revised = self.step("evidence", "merge", "--basis", "updated judgment", "--ref", "a@1")["evidence"]
        gaps = self.step("finish", "--check", expected=1)["gaps"]
        self.assertIn("current passing conclusions for criteria ['merge']", str(gaps))
        proof = self.step("coord", "receipts", "--assignment", reviewer)["coord"][reviewer]
        self.assertFalse(proof["criteria"]["merge"]["current"])
        brief = self.step("coord", "receipts", "--assignment", reviewer, "--brief")["coord"][reviewer]
        self.assertEqual(brief["criteria"]["merge"]["evidence_id"], evidence["evidence_id"])
        self.assertFalse(brief["criteria"]["merge"]["current"])

        reused = self.delegate("--input", "a@1", role="reviewer", bind=False)
        session = "session-" + reviewer
        self.step("bind", "--assignment", reused, "--session-id", session)
        check = [*review, "--evidence-id", str(revised["evidence_id"])]
        self.assertIn("fresh session", self.step("--as", reused, *check, expected=2))
        self.step("withdraw", "--assignment", reused, "--session-id", session, "--reason", "use a fresh reviewer")

        fresh = self.delegate("--input", "a@1", role="reviewer")
        self.step("--as", fresh, *check)
        self.handoff(fresh)
        self.assertEqual(self.step("finish")["status"], "complete")

    def test_independent_reuse_excludes_authors_and_their_upstream_work(self):
        self.start("shared-work", "--require", "independent-review")
        self.sources()
        member = self.delegate("--output-dir", "draft", "--input", "a@1", bind=False)
        self.step("bind", "--assignment", member, "--session-id", "session-" + member, "--thread-id", "author")
        self.publish("part", ("a@1",), actor=member)
        self.handoff(member, "part@1")
        self.publish("derived", ("part@1",))
        invalid = self.delegate("--input", "derived@1", role="reviewer", bind=False)
        self.step("bind", "--assignment", invalid, "--session-id", "session-" + member, expected=2)
        denied = self.step("bind", "--assignment", invalid, "--session-id", "different", "--thread-id", "author", expected=2)
        self.assertIn("independent session", denied)
        self.step("withdraw", "--assignment", invalid, "--reason", "upstream author")
        self.publish("other", ("b@1",))
        reviewer = self.delegate("--input", "other@1", role="reviewer", bind=False)
        self.step("bind", "--assignment", reviewer, "--session-id", "session-" + member)
        self.step(
            "--as", reviewer, "coord", "review", "--ref", "other@1", "--basis", "B only", "--verdict", "pass"
        )
        self.step(
            "handoff",
            "--assignment",
            reviewer,
            "--session-id",
            "session-" + member,
            "--summary",
            "checked B",
            "--verdict",
            "accepted",
        )
        self.evidence("other@1")
        self.step("finish", "--deliver", "other@1")

    def test_stage_must_support_outstanding_requirements(self):
        self.start("shared-work", "--require", "independent-review")
        blocked = self.step(
            "transition", "--name", "solo", "--architecture", "solo", "--reason", "change", "--check", expected=1
        )
        self.assertIn("independent-review", str(blocked["gaps"]))
        self.assertEqual(self.step("status")["current_stage"], "s1")

    def test_two_pass_policy_is_architecture_scoped(self):
        self.start("shared-work", "--require", "independent-review", "--require", "original-first")
        self.sources()
        extra = self.root / "C.csv"
        extra.write_text("04,E\n")
        self.step("add-input", "c", str(extra), "--format", "csv/v1")
        self.publish()
        self.evidence("table@1")
        self.step(
            "delegate",
            "reviewer",
            "--input",
            "table@1",
            "--responsibility",
            "check",
            "--question",
            "ok?",
            expected=2,
        )
        reviewer = self.delegate("--input", "a@1", "--input", "b@1", role="reviewer")
        actor = ["--as", reviewer]
        grant = ["coord", "grant-input", "--assignment", reviewer, "--input", "table@1"]
        self.step(*grant, expected=2)
        self.step(*actor, "artifacts", "--ref", "table@1", expected=2)
        self.step(*actor, "publish", "attempt", "file", "--format", "text", expected=2)
        self.step(*actor, "coord", "board", expected=2)
        self.assertEqual(self.step(*actor, "context")["actions"], ["coord:baseline"])
        self.step(*actor, "coord", "baseline", "--basis", "computed 5 rows")
        original = self.step(*actor, "context")
        self.assertEqual(original["actions"], [])
        self.assertIn("fresh reviewer", self.step(*grant, "--input", "c@1", expected=2))
        unchanged = self.step(*actor, "context")
        self.assertEqual(unchanged["revision"], original["revision"])
        self.assertEqual(unchanged["inputs"], original["inputs"])
        applied = self.step(*grant)
        repeat = self.step(*grant)
        self.assertEqual(repeat["coord"]["granted"], [])
        self.assertGreater(repeat["revision"], applied["revision"])
        staged = self.step(*actor, "context")
        self.assertIn("table@1", staged["inputs"])
        self.assertEqual(staged["actions"], ["coord:review"])
        denied = self.step(
            *actor, "coord", "review", "--ref", "a@1", "--verdict", "pass", "--basis", "original scanned", expected=2
        )
        self.assertIn("granted after the baseline", denied)
        self.handoff(reviewer, expected=2)
        self.step(
            *actor, "coord", "review", "--ref", "table@1", "--verdict", "pass", "--basis", "fourth column verified"
        )
        self.handoff(reviewer)
        self.step("finish", "--deliver", "table@1")
        proof = self.step("coord", "receipts", "--assignment", reviewer)["coord"][reviewer]
        self.assertEqual(proof["verdict"], "accepted")
        self.assertEqual(sorted(proof["baseline"]["refs"]), ["a@1", "b@1"])
        self.assertEqual(len(proof["grants"]), 1)
        self.assertLess(proof["baseline"]["revision"], proof["grants"][0]["revision"])
        self.assertLess(proof["grants"][0]["revision"], proof["reviews"]["table@1"]["revision"])
        self.assertTrue(proof["reviews"]["table@1"]["current"])
        brief = self.step("coord", "receipts", "--assignment", reviewer, "--brief")["coord"][reviewer]
        self.assertEqual(brief["grants"], proof["grants"])
        self.assertEqual(brief["baseline"], {k: proof["baseline"][k] for k in ("refs", "revision")})
        check = proof["reviews"]["table@1"]
        self.assertEqual(brief["reviews"]["table@1"], {k: check[k] for k in ("verdict", "revision", "current")})

    def test_board_requirement_can_be_scoped_to_the_calculation_phase(self):
        self.start("shared-work", "--stage-require", "workspace")
        self.step("coord", "note", "--text", "verified")
        move = ["transition", "--name", "signoff", "--architecture", "delegated-work", "--reason", "switch"]
        rev = self.step(*move, "--check")["revision"]
        self.step("--revision", str(rev), *move, "--request-id", "move")
        self.assertEqual(self.step("context")["required_features"], ["delegation"])
        self.assertEqual(self.step("status", "--stage", "s1")["stage"]["stage_requirements"], ["workspace"])
        self.assertEqual(self.step("coord", "--stage", "s1", "board")["coord"]["events"][0]["text"], "verified")
        self.start("shared-work", "--require", "workspace")
        self.assertIn("workspace", str(self.step(*move, "--check", expected=1)["gaps"]))
        self.start("shared-work", "--stage-require", "independent-review")
        self.assertIn("independent-review", str(self.step(*move, "--check", expected=1)["gaps"]))

    def test_three_architectures_without_a_dedicated_reviewer(self):
        for arch in ("solo", "shared-work", "delegated-work"):
            with self.subTest(arch=arch):
                activation = self.start(arch, "--expect", "table", "--by", "user")
                self.assertEqual(activation["architecture"]["chosen_by"], "user")
                self.sources()
                actor = None
                if arch == "delegated-work":
                    self.assertIn("cannot publish", self.step("publish", "x", "x", "--format", "test", expected=2))
                    actor = self.delegate("--input", "a@1", "--input", "b@1", "--output-dir", "author")
                path = self.publish(actor=actor)["artifact"]["path"]
                with open(path) as stream:
                    rows = stream.read().splitlines()
                self.assertEqual(["01", "02", "03"], [row[:2] for row in rows])
                self.assertEqual(sum("conflict" in r for r in rows), 1)
                self.assertEqual(sum(r.count("+") + 1 for r in rows), 5)
                if actor:
                    self.handoff(actor, "table@1")
                self.evidence("table@1")
                self.assertTrue(self.step("finish", "--check", "--deliver", "table@1")["ready"])
                self.assertEqual(len(self.step("team")["team"]), int(actor is not None))
                original = self.b.read_bytes()
                self.b.write_text("02,B\n03,E\n")
                self.step("finish", "--deliver", "table@1", expected=1)
                self.b.write_bytes(original)
                self.assertEqual(self.step("finish", "--deliver", "table@1")["status"], "complete")
                self.assertEqual(self.step("resume")["status"], "complete")

    def test_members_receive_only_explicit_child_outputs(self):
        self.configure(settings={"shared-work": {"max_members": 3, "member_delegation": True}})
        self.start("shared-work")
        self.sources()
        author = self.delegate("--input", "a@1", "--output-dir", "first")
        peer = self.delegate("--output-dir", "second")
        child = self.delegate("--input", "a@1", "--output-dir", "sub", parent=author)
        self.assertFalse(self.step("--as", author, "context")["delegation"]["allowed"])
        self.assertIn("main session", self.step("--as", author, "team", "--stage", "s1", expected=2))
        self.assertIn("unknown stage", self.step("team", "--stage", "missing", expected=2))
        self.publish("fleet", ("a@1",), actor=child)
        self.publish("extra", ("a@1",), actor=child)
        self.handoff(author, expected=2)
        self.handoff(child, "fleet@1", expected=2)
        self.handoff(child, "fleet@1", parent=author)
        self.assertTrue(self.handoff(child, "fleet@1", parent=author)["reused"])
        self.handoff(child, "extra@1", parent=author, expected=2)
        self.assertEqual(set(self.step("--as", author, "context")["produced"]), {"fleet@1"})
        self.assertEqual(set(self.step("--as", author, "artifacts")["artifacts"]), {"a@1", "fleet@1"})
        self.step("--as", peer, "artifacts", "--ref", "fleet@1", expected=2)
        self.publish("private", ("extra@1",), actor=author, expected=2)
        self.publish("summary", ("fleet@1",), actor=author)
        self.handoff(author, "summary@1")
        self.handoff(peer)
        self.evidence("summary@1")
        self.step("finish", "--check", "--deliver", "summary@1")
        self.a.write_text("changed")
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.assertIn("summary@1", self.step("status", "--brief")["stale"])
        self.step("finish", "--deliver", "summary@1", expected=1)

    def test_board_claim_and_release_with_private_messages(self):
        self.start("shared-work")
        member = self.delegate("--output-dir", "part")
        peer = self.delegate()
        self.step("--as", member, "delegate", "member", "--responsibility", "q", "--question", "q", expected=2)
        item = self.step("coord", "offer", "--text", "do it")["coord"]["item"]
        cmd = self.member_command(member, "coord", "claim", "--item", item)
        self.assertCountEqual([claim.returncode for claim in self.race(cmd, cmd)], [0, 2])
        self.step("--as", member, "coord", "message", "--to", "main", "--text", "hello")
        query = ["coord", "board", "--since", "2"]
        self.assertEqual(self.step(*query)["coord"]["events"][0]["text"], "hello")
        self.assertEqual(self.step("--as", peer, *query)["coord"]["events"], [])
        question = self.step("--as", member, "coord", "challenge", "--text", "why")["coord"]["item"]
        resolve = ["coord", "resolve", "--item", question, "--text", "reason"]
        self.step("--as", member, *resolve, expected=2)
        self.handoff(member, verdict="partial")
        self.handoff(peer)
        self.assertEqual(self.step("coord", "board")["coord"]["items"][item]["state"], "open")
        self.evidence()
        self.assertIn("challenge", str(self.step("finish", "--check", expected=1)))
        self.step(*resolve)
        self.assertTrue(self.step("finish")["ready"])

    def test_fact_batch_history_attribution_and_read_only_queries(self):
        self.start("shared-work")
        member = self.delegate("--output-dir", "part")
        payload = {"id": "check-1", "title": "Missing ID", "status": "open", "tags": ["order"]}
        add = ["--as", member, "coord", "add-fact", "--data", "-", "--request-id", "facts"]
        self.step(*add, stdin=json.dumps([payload, payload]), expected=2)
        self.step(*add, stdin=json.dumps(dict(payload, source_agent="main")), expected=2)
        self.assertEqual(self.step("coord", "facts")["coord"], [])
        first = self.step(*add, stdin=json.dumps(payload))["coord"][0]
        self.assertTrue(self.step(*add, stdin=json.dumps(payload))["reused"])
        self.assertEqual(first["source_agent"], member)
        self.assertEqual(self.step("coord", "questions")["coord"], [first])
        update = json.dumps({"id": "check-1", "status": "resolved", "data": {"row": 5}})
        changed = self.step("coord", "update-fact", "--data", update)
        self.assertEqual(self.step("coord", "questions")["coord"], [])
        history = self.step("coord", "facts", "--query", "missing", "--tag", "order", "--history")
        self.assertEqual(history["revision"], changed["revision"])
        self.assertEqual(history["coord"], [first, *changed["coord"]])
        self.assertEqual(history["coord"][1]["source_agent"], "main")
        self.assertEqual(history["coord"][1]["revision"], 2)
