"""End-to-end contracts of the built-in architectures."""

import json

from cli_fixture import ProjectCase


class Solo(ProjectCase):
    def test_batch_self_check_and_explicit_criterion(self):
        activation = self.start("solo", "--by", "user")
        self.assertEqual(activation["architecture"]["chosen_by"], "user")
        self.assertEqual(activation["acceptance"], ["merge"])
        self.sources()
        self.publish_batch(["draft", "final"])
        self.assertFalse(self.step("finish", "--check", "--deliver", "final@1", expected=1)["ready"])
        self.evidence("final@1")
        result = self.step("finish", "--deliver", "final@1")
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["acceptance_versions"], ["final@1"])
        self.assertEqual(result["acceptance_receipts"], [])
        self.assertEqual(self.start("solo", "--criterion", "explicit")["acceptance"], ["explicit"])


class DelegatedWork(ProjectCase):
    def test_rework_requires_review_of_replaced_and_unchecked_outputs(self):
        self.start("delegated-work", "--require", "independent-review", "--expect", "index")
        self.sources()
        writer = self.delegate("--input", "a@1", "--output-dir", "first")
        self.publish_batch(["summary", "details", "index"], actor=writer)
        self.handoff(writer, "summary@1", "details@1", "index@1")
        self.evidence("summary@1", "details@1", "index@1")
        reviewer = self.delegate("--input", "summary@1", "--input", "details@1", "--input", "index@1",
                                 role="reviewer", bind=False)
        self.step("bind", "--assignment", reviewer, "--session-id", "session-" + writer, expected=2)
        self.step("bind", "--assignment", reviewer, "--session-id", "session-" + reviewer)
        self.step("--as", reviewer, "review", "--ref", "details@1", "--verdict", "pass", "--basis", "checked")
        self.step("--as", reviewer, "review", "--ref", "summary@1", "--verdict", "fail", "--basis", "bad total")
        self.handoff(reviewer)
        partial = ["--deliver", "summary@1", "--deliver", "details@1"]
        gaps = self.step("finish", "--check", *partial, expected=1)["gaps"]
        self.assertIn("select expected deliverables: ['index']", gaps)
        gaps = self.step("finish", "--check", *partial, "--deliver", "index@1", expected=1)["gaps"]
        self.assertIn("current passing conclusions for ['index@1', 'summary@1']", str(gaps))

        editor = self.delegate("--input", "a@1", "--output-dir", "second", "--supersede", "summary@1")
        self.publish("details", ("a@1",), actor=editor, expected=2)
        self.publish("summary", ("a@1",), actor=editor)
        self.handoff(editor, "summary@2")
        self.evidence("summary@2", "details@1", "index@1")
        selected = ["--deliver", "summary@2", "--deliver", "details@1", "--deliver", "index@1"]
        gaps = self.step("finish", "--check", *selected, expected=1)["gaps"]
        self.assertIn("current passing conclusions for ['index@1', 'summary@2']", str(gaps))
        last = self.delegate("--input", "summary@2", "--input", "index@1", role="reviewer")
        self.step("--as", last, "review", "--ref", "summary@2", "--ref", "index@1", "--basis", "checked",
                  "--verdict", "pass")
        self.handoff(last)
        self.assertEqual(self.step("finish", *selected)["status"], "complete")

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
        command = ["--as", reviewer, "review", "--criterion", "merge", "--basis", "checked",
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
        grant = ["grant-input", "--assignment", reviewer, "--input", "table@1"]
        self.step(*grant, expected=2)
        self.step("--as", reviewer, "baseline", "--basis", "computed independently")
        self.step(*grant, "--request-id", "release")
        self.assertTrue(self.step(*grant, "--request-id", "release")["reused"])
        self.step("--as", reviewer, "review", "--ref", "table@1", "--verdict", "pass", "--basis", "agrees")
        self.handoff(reviewer)
        self.assertTrue(self.step("finish", "--deliver", "table@1")["ready"])


class SharedWork(ProjectCase):
    def test_board_claim_cannot_replace_a_current_member_receipt(self):
        initial = self.start("shared-work", "--by", "user", "--delivery-dir", "delivery")
        self.assertEqual(initial["guidance"]["next"]["action"], "delegate")
        item = self.step("offer", "--text", "merge files")["result"]["item"]
        self.step("claim", "--item", item)
        self.step("done", "--item", item, "--text", "merged")
        self.sources()
        self.publish()
        self.evidence("table@1")
        self.handoff(self.delegate(role="reviewer"))
        self.handoff(self.delegate(), verdict="partial")
        self.assertEqual(self.step("context", "--brief")["guidance"]["next"], initial["guidance"]["next"])
        for command in (["deliver", "--ref", "table@1", "--request-id", "first"],
                        ["finish", "--deliver", "table@1"],
                        ["transition", "--architecture", "solo", "--name", "close", "--reason", "done", "--check"]):
            self.assertIn("implementation receipt", str(self.step(*command, expected=1)["gaps"]))
        self.assertFalse((self.root / "delivery").exists())
        member = self.delegate("--input", "a@1")
        self.handoff(member)
        self.assertNotIn("next", self.step("context")["guidance"])
        self.a.write_text("updated")
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.assertEqual(self.step("context")["guidance"]["next"]["action"], "delegate")

    def test_independent_judgment_review_tracks_the_evidence_id(self):
        self.start("shared-work", "--require", "independent-review")
        self.sources()
        self.handoff(self.delegate("--input", "a@1"))
        evidence = self.evidence("a@1")["evidence"]
        reviewer = self.delegate("--input", "a@1", role="reviewer")
        review = ["review", "--criterion", "merge", "--basis", "independently checked", "--verdict", "pass"]
        self.step("--as", reviewer, *review, "--evidence-id", "1", expected=2)
        self.step("--as", reviewer, *review, "--evidence-id", str(evidence["evidence_id"]))
        self.handoff(reviewer)
        self.assertTrue(self.step("finish", "--check")["ready"])

        revised = self.step("evidence", "merge", "--basis", "updated judgment", "--ref", "a@1")["evidence"]
        gaps = self.step("finish", "--check", expected=1)["gaps"]
        self.assertIn("current passing conclusions for criteria ['merge']", str(gaps))
        proof = self.step("receipts", "--assignment", reviewer)["result"][reviewer]
        self.assertFalse(proof["criteria"]["merge"]["current"])
        brief = self.step("receipts", "--assignment", reviewer, "--brief")["result"][reviewer]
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
            "--as", reviewer, "review", "--ref", "other@1", "--basis", "B only", "--verdict", "pass"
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

    def test_original_first_grants_and_review_receipts(self):
        self.start("shared-work", "--require", "independent-review", "--require", "original-first")
        self.sources()
        self.handoff(self.delegate("--input", "a@1"))
        self.publish("table", ("a@1",))
        self.evidence("table@1")
        self.step("delegate", "reviewer", "--input", "table@1", "--responsibility", "check", "--question", "ok?",
                  expected=2)
        reviewer = self.delegate("--input", "a@1", role="reviewer")
        actor = ["--as", reviewer]
        grant = ["grant-input", "--assignment", reviewer, "--input", "table@1"]
        self.step(*grant, expected=2)
        self.step(*actor, "artifacts", "--ref", "table@1", expected=2)
        self.step(*actor, "publish", "attempt", "file", "--format", "text", expected=2)
        self.step(*actor, "board", expected=2)
        self.assertEqual(self.step(*actor, "context")["actions"], ["baseline"])
        self.step(*actor, "baseline", "--basis", "checked original")
        original = self.step(*actor, "context")
        self.assertEqual(original["actions"], [])
        self.assertIn("fresh reviewer", self.step(*grant, "--input", "b@1", expected=2))
        unchanged = self.step(*actor, "context")
        self.assertEqual(unchanged["revision"], original["revision"])
        self.assertEqual(unchanged["inputs"], original["inputs"])
        applied = self.step(*grant)
        repeat = self.step(*grant)
        self.assertEqual(repeat["result"]["granted"], [])
        self.assertGreater(repeat["revision"], applied["revision"])
        staged = self.step(*actor, "context")
        self.assertIn("table@1", staged["inputs"])
        self.assertEqual(staged["actions"], ["review"])
        denied = self.step(
            *actor, "review", "--ref", "a@1", "--verdict", "pass", "--basis", "original scanned", expected=2
        )
        self.assertIn("granted after the baseline", denied)
        self.handoff(reviewer, expected=2)
        self.step(
            *actor, "review", "--ref", "table@1", "--verdict", "pass", "--basis", "matches baseline"
        )
        self.handoff(reviewer)
        self.step("finish", "--deliver", "table@1")
        proof = self.step("receipts", "--assignment", reviewer)["result"][reviewer]
        self.assertEqual(proof["verdict"], "accepted")
        self.assertEqual(proof["baseline"]["refs"], ["a@1"])
        self.assertEqual(len(proof["grants"]), 1)
        self.assertLess(proof["baseline"]["revision"], proof["grants"][0]["revision"])
        self.assertLess(proof["grants"][0]["revision"], proof["reviews"]["table@1"]["revision"])
        self.assertTrue(proof["reviews"]["table@1"]["current"])
        brief = self.step("receipts", "--assignment", reviewer, "--brief")["result"][reviewer]
        self.assertEqual(brief["grants"], proof["grants"])
        self.assertEqual(brief["baseline"], {k: proof["baseline"][k] for k in ("refs", "revision")})
        check = proof["reviews"]["table@1"]
        self.assertEqual(brief["reviews"]["table@1"], {k: check[k] for k in ("verdict", "revision", "current")})

    def test_stage_requirements_expire_only_after_exit_checks(self):
        self.start("shared-work", "--stage-require", "workspace")
        self.handoff(self.delegate())
        move = ["transition", "--name", "signoff", "--architecture", "delegated-work", "--reason", "switch"]
        rev = self.step(*move, "--check")["revision"]
        self.step("--revision", str(rev), *move, "--request-id", "move")
        self.assertEqual(self.step("context")["required_features"], ["delegation"])
        self.assertEqual(self.step("status", "--stage", "s1")["stage"]["stage_requirements"], ["workspace"])

        for flag, feature, target in (
            ("--require", "workspace", "delegated-work"),
            ("--require", "independent-review", "solo"),
            ("--stage-require", "independent-review", "delegated-work"),
        ):
            with self.subTest(flag=flag, feature=feature, target=target):
                self.start("shared-work", flag, feature)
                result = self.step("transition", "--name", "next", "--architecture", target, "--reason", "switch",
                                   "--check", expected=1)
                self.assertIn(feature, str(result["gaps"]))
                self.assertEqual(self.step("status")["current_stage"], "s1")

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
        item = self.step("offer", "--text", "do it")["result"]["item"]
        cmd = self.member_command(member, "claim", "--item", item)
        self.assertCountEqual([claim.returncode for claim in self.race(cmd, cmd)], [0, 2])
        self.step("--as", member, "message", "--to", "main", "--text", "hello")
        query = ["board", "--since", "2"]
        self.assertEqual(self.step(*query)["result"]["events"][0]["text"], "hello")
        self.assertEqual(self.step("--as", peer, *query)["result"]["events"], [])
        question = self.step("--as", member, "challenge", "--text", "why")["result"]["item"]
        resolve = ["resolve", "--item", question, "--text", "reason"]
        self.step("--as", member, *resolve, expected=2)
        self.handoff(member, verdict="partial")
        self.handoff(peer)
        self.assertEqual(self.step("board")["result"]["items"][item]["state"], "open")
        self.evidence()
        self.assertIn("challenge", str(self.step("finish", "--check", expected=1)))
        self.step(*resolve)
        self.assertTrue(self.step("finish")["ready"])

    def test_fact_batch_history_attribution_and_read_only_queries(self):
        self.start("shared-work")
        member = self.delegate("--output-dir", "part")
        payload = {"id": "check-1", "title": "Missing ID", "status": "open", "tags": ["order"]}
        add = ["--as", member, "add-fact", "--data", "-", "--request-id", "facts"]
        self.step(*add, stdin=json.dumps([payload, payload]), expected=2)
        self.step(*add, stdin=json.dumps(dict(payload, source_agent="main")), expected=2)
        self.assertEqual(self.step("facts")["result"], [])
        first = self.step(*add, stdin=json.dumps(payload))["result"][0]
        self.assertTrue(self.step(*add, stdin=json.dumps(payload))["reused"])
        self.assertEqual(first["source_agent"], member)
        self.assertEqual(self.step("facts", "--source-agent", member)["result"], [first])
        self.assertEqual(self.step("facts", "--source-agent", "main")["result"], [])
        self.assertEqual(self.step("questions")["result"], [first])
        update = json.dumps({"id": "check-1", "status": "resolved", "data": {"row": 5}})
        changed = self.step("update-fact", "--data", update)
        self.assertEqual(self.step("questions")["result"], [])
        history = self.step("facts", "--query", "missing", "--tag", "order", "--history")
        self.assertEqual(history["revision"], changed["revision"])
        self.assertEqual(history["result"], [first, *changed["result"]])
        self.assertEqual(history["result"][1]["source_agent"], "main")
        self.assertEqual(history["result"][1]["revision"], 2)
