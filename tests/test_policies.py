from cli_fixture import ProjectCase


class Policy(ProjectCase):
    def test_independent_judgment_review_tracks_the_evidence_revision(self):
        self.start("shared-work", "--require", "independent-review")
        self.sources()
        evidence = self.evidence("a@1")["evidence"]
        reviewer = self.delegate("--input", "a@1", role="reviewer")
        review = ["coord", "review", "--criterion", "merge", "--basis", "independently checked", "--verdict", "pass"]
        self.step("--as", reviewer, *review, "--evidence-revision", "1", expected=2)
        self.step("--as", reviewer, *review, "--evidence-revision", str(evidence["revision"]))
        self.handoff(reviewer)
        self.assertTrue(self.step("finish", "--check")["ready"])

        revised = self.step("evidence", "merge", "--basis", "updated judgment", "--ref", "a@1")["evidence"]
        gaps = self.step("finish", "--check", expected=1)["gaps"]
        self.assertIn("current passing conclusions for criteria ['merge']", str(gaps))
        proof = self.step("coord", "receipts", "--assignment", reviewer)["coord"][reviewer]
        self.assertFalse(proof["criteria"]["merge"]["current"])
        brief = self.step("coord", "receipts", "--assignment", reviewer, "--brief")["coord"][reviewer]
        self.assertEqual(brief["criteria"]["merge"]["evidence_revision"], evidence["revision"])
        self.assertFalse(brief["criteria"]["merge"]["current"])

        reused = self.delegate("--input", "a@1", role="reviewer", bind=False)
        session = "session-" + reviewer
        self.step("bind", "--assignment", reused, "--session-id", session)
        check = [*review, "--evidence-revision", str(revised["revision"])]
        self.assertIn("fresh session", self.step("--as", reused, *check, expected=2))
        self.step("withdraw", "--assignment", reused, "--session-id", session, "--reason", "use a fresh reviewer")

        fresh = self.delegate("--input", "a@1", role="reviewer")
        self.step("--as", fresh, *check)
        self.handoff(fresh)
        self.assertEqual(self.step("finish")["status"], "complete")

    def test_board_requirement_can_be_scoped_to_the_calculation_phase(self):
        self.start("shared-work", "--stage-require", "workspace")
        self.step("work", "note", "verified")
        move = ["transition", "--name", "signoff", "--architecture", "delegated-work", "--reason", "switch"]
        rev = self.step(*move, "--check")["revision"]
        self.step("--revision", str(rev), *move, "--request-id", "move")
        self.assertEqual(self.step("context")["required_features"], ["delegation"])
        self.assertEqual(self.step("status", "--stage", "s1")["stage"]["stage_requirements"], ["workspace"])
        self.assertEqual(self.step("work", "--stage", "s1", "list")["work"]["events"][0]["text"], "verified")
        self.start("shared-work", "--require", "workspace")
        self.assertIn("workspace", str(self.step(*move, "--check", expected=1)["gaps"]))
        self.start("shared-work", "--stage-require", "independent-review")
        self.assertIn("independent-review", str(self.step(*move, "--check", expected=1)["gaps"]))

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
        self.step(*actor, "work", "list", expected=2)
        self.assertEqual(self.step(*actor, "context")["commands"], ["baseline"])
        self.step(*actor, "coord", "baseline", "--basis", "computed 5 rows")
        original = self.step(*actor, "context")
        self.assertEqual(original["commands"], [])
        self.assertIn("fresh reviewer", self.step(*grant, "--input", "c@1", expected=2))
        unchanged = self.step(*actor, "context")
        self.assertEqual(unchanged["revision"], original["revision"])
        self.assertEqual(unchanged["inputs"], original["inputs"])
        applied = self.step(*grant)
        repeat = self.step(*grant)
        self.assertEqual(repeat["coord"]["granted"], [])
        self.assertEqual(repeat["revision"], applied["revision"])
        staged = self.step(*actor, "context")
        self.assertIn("table@1", staged["inputs"])
        self.assertEqual(staged["commands"], ["review"])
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

    def test_independent_reuse_excludes_authors_and_their_upstream_work(self):
        self.start("shared-work", "--require", "independent-review")
        self.sources()
        member = self.delegate("--output-dir", "draft", "--input", "a@1")
        self.publish("part", ("a@1",), actor=member)
        self.handoff(member, "part@1")
        self.publish("derived", ("part@1",))
        invalid = self.delegate("--input", "derived@1", role="reviewer", bind=False)
        self.step("bind", "--assignment", invalid, "--session-id", "session-" + member, expected=2)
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

    def test_missing_item_and_rework_by_new_actor(self):
        names = [f"table{i}" for i in range(13)]
        refs = [name + "@1" for name in names]
        self.start(
            "delegated-work", "--require", "independent-review", *[v for name in names for v in ("--expect", name)]
        )
        self.sources()
        first = self.delegate("--input", "a@1", "--output-dir", "first")
        for name in names:
            self.publish(name, ("a@1",), actor=first)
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

    def test_stage_must_support_outstanding_requirements(self):
        self.start("shared-work", "--require", "independent-review")
        blocked = self.step(
            "transition", "--name", "solo", "--architecture", "solo", "--reason", "change", "--check", expected=1
        )
        self.assertIn("independent-review", str(blocked["gaps"]))
        self.assertEqual(self.step("status")["current_stage"], "s1")
