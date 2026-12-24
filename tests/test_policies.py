"""Conformance checks for independent API 6 architectures."""

import json
import shutil
from functools import partial
from unittest.mock import patch

from cli_fixture import PACKAGE, ProjectCase
from trellis.catalog import Architecture, Project
from trellis.kernel import policy
from trellis.hosts import Host
from trellis.capabilities.contract import Decision, Driver, Operation, Request
from trellis.kernel.store import ConcurrentChange
from trellis.capabilities.assembly.state import Store


class Policy(ProjectCase):
    def test_api_and_view_cost(self):
        methods = {key for key in dir(Driver) if not key.startswith("_")}
        self.assertEqual(methods, {"guidance", "decide", "observe", "acceptance"})
        for name, count in (("basic", 0), ("flow", 1)):
            self.start(name)
            self.sources()
            with patch.object(policy, "kernel_view", wraps=policy.kernel_view) as views:
                self.step("context", "--brief")
                self.assertEqual(views.call_count, count)
                views.reset_mock()
                self.publish_batch(["a1", "a2", "a3", "a4"])
                self.assertEqual(views.call_count, count * 2)
        self.assertEqual(self.step("coord", "inspect")["coord"]["versions"],
                         ["a@1", "b@1", "a1@1", "a2@1", "a3@1", "a4@1"])

    def test_default_is_opt_in_and_scoped(self):
        catalog = self.root / "catalog"
        shutil.copytree(PACKAGE / "tests/catalog/basic", catalog / "empty")
        manifest = catalog / "empty/architecture.json"
        spec = json.loads(manifest.read_text())
        del spec["default_criterion"]
        manifest.write_text(json.dumps(spec))
        shutil.copytree(PACKAGE / "tests/catalog/basic", catalog / "basic")
        self.configure(architectures=str(catalog))
        for explicit in (False, True):
            flags = ["--criterion", "checked"] if explicit else []
            self.start("basic", *flags)
            move = ["transition", "--name", "next", "--architecture", "empty", "--reason", "ready"]
            self.step("--revision", "1", *move, "--request-id", "move")
            self.assertEqual(self.step("context")["acceptance"], ["checked"] if explicit else [])
            self.sources()
            self.publish()
            if explicit:
                self.step("finish", "--check", expected=1)
                self.step("evidence", "checked", "--ref", "table@1", "--basis", "checked")
            else:
                self.step("finish", "--check")
                self.step("evidence", "--basis", "checked", expected=2)
                self.step("evidence", "--ref", "table@1", "--basis", "checked")
            self.step("finish", "--deliver", "table@1")

    def test_same_facts_different_evidence_strategies(self):
        for latest in (False, True):
            for expected in (False, True):
                self.configure(settings={"flow": {"latest": latest}})
                self.start("flow", *(["--expect", "report"] if expected else []))
                self.sources()
                old = self.evidence("a@1")["evidence"]["evidence_id"]
                new = self.evidence("b@1")["evidence"]["evidence_id"]
                self.b.write_text(self.b.read_text() + "04,Q\n")
                self.assertIn("b@1", self.step("status")["stale"])
                check = self.step("finish", "--check", expected=int(latest or expected))
                self.assertEqual(latest, new in str(check["gaps"]))
                self.assertEqual(expected, "report" in str(check["gaps"]))
                if not latest:
                    self.assertEqual(check["acceptance_evidence"], [old])
                if check["ready"]:
                    self.step("finish")
                    self.assertEqual(self.step("resume")["completion"]["acceptance_evidence"], [old])

    def test_single_and_bulk_fact_identity(self):
        for bulk in (True, False):
            self.start("flow", "--criterion", "A", "--criterion", "B")
            rows = [{"criterion": key, "basis": "checked"} for key in "AB"]
            if bulk:
                items = self.step("evidence", "--batch", "-", "--request-id", "bulk", stdin=json.dumps(rows))["results"]
            else:
                items = [self.step("evidence", key, "--basis", "checked")["evidence"] for key in "AB"]
            ids = [item["evidence_id"] for item in items]
            self.assertNotEqual(*ids)
            self.assertEqual(bulk, items[0]["revision"] == items[1]["revision"])
            self.assertEqual(self.step("evidence", "A", "--basis", "checked")["evidence"], items[0])
            for limit in range(3):
                self.step("coord", "select", "--ids", "-", stdin=json.dumps(ids[:limit]))
                check = self.step("finish", "--check", expected=int(limit < 2))
                self.assertEqual(check["acceptance_evidence"], ids[:limit])
                self.assertEqual(check["gaps"], [f"add current evidence for: {key}" for key in "AB"[limit:]])
            self.step("finish")
            self.assertEqual(self.step("status", "--detail")["completion"]["acceptance_evidence"], ids)

    def test_task_identity_replay_and_reassignment(self):
        self.start()
        args = ["delegate", "member", "--question", "q", "--responsibility", "r", "--task-key", "invoice/1",
                "--request-id"]
        command = [*self.entry, "--work", self.work_id, *args, "once"]
        results = self.race(command, command)
        for result in results:
            self.assertEqual(result.returncode, 0, result.stderr)
        first, second = [json.loads(result.stdout) for result in results]
        self.assertEqual(first["member_entry"], second["member_entry"])
        self.assertEqual(sum("call" in row for row in (first, second)), 1)
        self.assertNotIn(first["member_entry"][-1].split("=", 1)[1], (self.directory / "work.json").read_text())
        key = first["assignment"]["assignment_id"]
        self.step(*args, "once", "--output-dir", "other", expected=2)
        bound = self.step("bind", "--assignment", key, "--session-id", "session-" + key)
        self.assertEqual(bound["assignment"]["task_key"], "invoice/1")
        self.assertEqual(self.handoff(key)["reply"]["task_key"], "invoice/1")
        self.assertTrue(self.step(*args, "once")["reused"])
        self.step(*args, "again")
        self.assertEqual([a["task_key"] for a in self.step("team")["team"]], ["invoice/1"] * 2)
        self.assertEqual(len(self.step("resume")["assignments"]), 2)

    def test_real_output_guidance_and_stale_input(self):
        self.start()
        self.sources()
        output = {"name": "report", "path": "out/report.txt", "format": "txt"}
        actor = self.delegate("--input", "a@1", "--output-dir", "part", "--output", json.dumps(output))
        context = self.step("--as", actor, "context")
        command, = context["publish_commands"]
        self.assertEqual(command, ["publish", "report", "out/report.txt", "--format", "txt", "--source", "a@1"])
        self.assertNotIn("b@1", str(context))
        self.assertNotIn("versions", str(context))
        root = self.output_dir(actor) / "out"
        root.mkdir()
        (root / "report.txt").write_text("first")
        self.step("--as", actor, *command)
        submitted = self.step("--as", actor, "context")
        self.assertNotIn("publish_commands", submitted)
        self.assertIn("report@1", submitted["produced"])
        self.a.write_text("changed")
        context = self.step("--as", actor, "context")
        self.assertNotIn("publish", context["actions"])
        self.assertIn("a@1", context["blocked"]["publish"])
        self.step("--as", actor, *command, expected=2)
        recorder = self.delegate(role="recorder")
        self.assertEqual(self.step("--as", recorder, "context")["actions"], ["evidence"])
        self.step("--as", recorder, "evidence", "merge", "--basis", "ok")
        self.step("--as", recorder, "cancel", "no", expected=2)

    def test_operations_and_private_state_are_atomic(self):
        self.start()
        self.sources()
        actor = self.delegate()
        grant = ["coord", "grant", "--assignment", actor, "--input"]
        original = self.step("coord", "inspect")["coord"]
        self.step(*grant, "a@1")
        self.assertEqual(self.step("coord", "inspect")["coord"], original)
        self.assertIn("a@1", self.step("--as", actor, "context")["inputs"])
        path = self.directory / "work.json"
        before = path.read_bytes()
        command = [*grant, "b@1", "--record", "--request-id", "grant"]
        self.step(*command, "--input", "missing@1", expected=2)
        preview = self.step(*command, "--check")
        self.assertEqual(preview["changes"][0]["refs"], ["b@1"])
        self.assertEqual(path.read_bytes(), before)
        self.step(*command)
        self.assertTrue(self.step(*command)["reused"])
        self.assertEqual(self.step("coord", "inspect")["coord"]["grants"], 1)
        self.assertIn("b@1", self.step("--as", actor, "context")["inputs"])
        self.step(*command, "--input", "a@1", expected=2)
        project = Project(self.root)
        store = Store(Host("codex", project).environment, self.work_id, partial(Architecture, project=project))
        work = store.load()
        view = policy.kernel_view(work)
        with self.assertRaises(TypeError):
            view.state["grants"] = 42
        with self.assertRaises(TypeError):
            view.state["versions"][0] = "invalid"
        self.assertTrue(view.query("provenance", "current", ["a@1"]))
        self.assertEqual(view.ext("delegation").assignments[actor].inputs, ("a@1", "b@1"))
        direct = work.model.driver().decide(view, Request("coord:grant", {
            "assignment": actor, "input": ("b@1",), "record": True,
        }))
        self.assertEqual(direct, Decision({"record": True}, (Operation("provenance", "grant-inputs", {"assignment_id": actor, "refs": ("b@1",)}),)))

    def test_retry_reads_stdin_once(self):
        self.start()
        commit = Store.commit
        attempts = []

        def conflict(store, work, **kwargs):
            attempts.append(work)
            if len(attempts) == 1:
                raise ConcurrentChange
            return commit(store, work, **kwargs)

        with patch.object(Store, "commit", conflict):
            self.step("coord", "select", "--ids", "-", "--request-id", "read", stdin='["only"]')
        self.assertEqual(len(attempts), 2)
        self.assertEqual(self.step("coord", "inspect")["coord"]["ids"], ["only"])

    def test_rounds_and_early_selection(self):
        self.start()
        first, second = self.delegate(), self.delegate()
        for vote in ("reject", "approve"):
            for member in (first, second):
                self.step("--as", member, "coord", "vote", "--choice", vote)
        rounds = self.step("coord", "inspect")["coord"]["rounds"]
        self.assertEqual(rounds, [{first: vote, second: vote} for vote in ("reject", "approve")])
        self.handoff(first)
        preview = self.step("coord", "choose", "--winner", first, "--check")
        self.assertEqual(preview["close_assignments"], {second: "candidate selected"})
        self.step("coord", "choose", "--winner", first)
        self.assertEqual(self.step("coord", "inspect")["coord"]["winner"], first)
        self.assertIn(second, self.step("resume")["pending_host_cleanup"])
        self.evidence()
        self.step("finish")

    def test_stage_must_support_outstanding_requirements(self):
        self.start("flow", "--require", "workspace")
        blocked = self.step("transition", "--name", "signoff", "--architecture", "basic", "--reason", "change",
                            "--check", expected=1)
        self.assertIn("workspace", str(blocked["gaps"]))
        self.assertEqual(self.step("status")["current_stage"], "s1")

    def test_host_and_cli_task_context_follow_grant_replacement(self):
        self.start()
        self.sources()
        actor = self.delegate("--input", "a@1", "--output-dir", "part")
        project = Project(self.root)
        host = Host("codex", project)
        member_key = self.members[actor][-1].split("=", 1)[1]

        def compare():
            result = host.member_context(self.work_id, partial(Architecture, project=project), actor, member_key)
            self.assertEqual(result, self.step("--as", actor, "context"))
            return result

        self.assertIn("publish", compare()["actions"])
        self.a.write_text("updated")
        self.assertNotIn("publish", compare()["actions"])
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.step("coord", "grant", "--assignment", actor, "--input", "a@2")
        refreshed = compare()
        self.assertIn("publish", refreshed["actions"])
        self.assertEqual(list(refreshed["inputs"]), ["a@2"])
        self.step("--as", actor, "artifacts", "--ref", "a@1", expected=2)

    def test_join_recomputes_only_stale_branch(self):
        self.start()
        self.sources()
        join = ["coord", "join", "--keys", "left", "--keys", "right"]
        for task, ref in (("left", "a@1"), ("right", "b@1")):
            member = self.delegate("--task-key", task, "--input", ref, "--output-dir", task)
            self.publish(task, (ref,), actor=member)
            self.handoff(member, task + "@1")
        self.assertEqual(self.step(*join)["coord"], {"left": ["left@1"], "right": ["right@1"]})
        self.a.write_text("updated")
        self.step("add-input", "a", str(self.a), "--format", "csv/v1")
        self.assertIn("['left']", self.step(*join, expected=2))
        member = self.delegate("--task-key", "left", "--input", "a@2", "--output-dir", "next", "--supersede", "left@1")
        self.publish("left", ("a@2",), actor=member)
        self.handoff(member, "left@2")
        self.assertEqual(self.step(*join)["coord"], {"left": ["left@2"], "right": ["right@1"]})

    def test_observer_failure_rolls_back_grant_and_receipt(self):
        self.configure(settings={"flow": {"fail_observe": True}})
        self.start()
        self.sources()
        member = self.delegate()
        command = ["coord", "grant", "--input", "a@1", "--assignment", member, "--request-id", "retry"]
        before = (self.directory / "work.json").read_bytes()
        self.assertIn("reject combined", self.step(*command, "--record", expected=2))
        self.assertEqual((self.directory / "work.json").read_bytes(), before)
        self.assertFalse(self.step("--as", member, "context")["inputs"])
        self.step(*command)

    def test_delivery_cannot_close_assignments(self):
        self.configure(settings={"flow": {"forbidden_close": True}})
        self.start("flow", "--delivery-dir", "delivery")
        member = self.delegate()
        self.sources()
        self.publish()
        self.evidence("table@1")
        error = self.step("deliver", "--ref", "table@1", "--batch-dir", "first", "--request-id", "one", expected=2)
        self.assertIn("cannot close", error)
        self.assertIn(member, self.step("status")["pending_assignments"])
        self.assertFalse((self.root / "delivery").exists())

    def test_auto_selection_skips_obsolete_declarations(self):
        self.install()
        shutil.copytree(PACKAGE / "tests/catalog/basic", self.root / "outside/new")
        old = self.root / "outside/old"
        old.mkdir()
        (old / "architecture.json").write_text(json.dumps({"schema_version": 1, "architecture_api": 4, "title": "Old"}))
        self.configure(architectures="outside", default_architecture="old")
        self.assertEqual(self.call("architectures"), ["new"])
        self.assertEqual(self.call("activate", "--outcome", "check")["architecture"]["id"], "new")
        detail = self.call("discover", "--detail")["architectures"]
        self.assertTrue(detail["new"]["compatible"])
        self.assertFalse(detail["old"]["compatible"])
        error = self.call("activate", "--outcome", "check", "--architecture", "old", expected=2)
        self.assertIn("found architecture_api 4", error)

    def test_grant_requires_operation_permission_and_bound_direct_child(self):
        self.configure(settings={"flow": {"member_delegation": True}})
        self.start()
        self.sources()
        parent = self.delegate("--input", "a@1", "--output-dir", "first")
        child = self.delegate(parent=parent)
        unbound = self.delegate(bind=False)
        for target in (child, unbound):
            self.step("coord", "grant", "--assignment", target, "--input", "a@1", expected=2)
        self.assertFalse(self.step("--as", child, "context")["inputs"])
        catalog = self.root / "outside/limited"
        shutil.copytree(PACKAGE / "tests/catalog/flow", catalog)
        manifest = catalog / "architecture.json"
        spec = json.loads(manifest.read_text())
        spec["permissions"]["main"].remove("grant-inputs")
        manifest.write_text(json.dumps(spec))
        self.configure(architectures="outside")
        self.start("limited")
        self.sources()
        child = self.delegate()
        error = self.step("coord", "grant", "--assignment", child, "--input", "a@1", expected=2)
        self.assertIn("cannot grant-inputs", error)
        self.assertFalse(self.step("--as", child, "context")["inputs"])

    def test_instance_is_part_of_request_identity(self):
        self.start()
        note = ["coord", "note", "--text", "ready", "--request-id", "note"]
        before = self.step(*note)
        self.assertTrue(self.step(*note)["reused"])
        self.step("--revision", str(before["revision"]), "transition", "--architecture", "flow", "--name", "next",
                  "--reason", "another round", "--request-id", "transition")
        self.step(*note, expected=2)
        self.assertEqual(self.step("coord", "inspect")["coord"], {"phase": "activated"})
        old = self.step("coord", "--stage", "s1", "inspect")["coord"]
        self.assertEqual(old, {"phase": "sealed", "notes": ["ready"]})
        self.step("coord", "--stage", "s1", "note", "--text", "late", expected=2)

    def test_reconcile_receipt_and_read_only_retries(self):
        self.start()
        self.step("block", "waiting")
        first = self.step("resume", "--request-id", "return")
        self.assertEqual(first["status"], "active")
        again = self.step("resume", "--request-id", "return")
        self.assertTrue(again["reused"])
        self.assertEqual(again["revision"], first["revision"])
        self.step("resume", "--request-id", "return", "--no-live-sessions", expected=2)
        self.step("coord", "inspect", "--request-id", "read", expected=2)
        self.assertEqual(self.step("status")["revision"], first["revision"])

    def test_policy_support_is_verified_but_never_added_to_delivery(self):
        self.configure(settings={"flow": {"support": "support@1"}})
        self.start("flow", "--expect", "report", "--delivery-dir", "output")
        self.sources()
        self.publish("support", ("b@1",))
        self.publish("report", ("a@1",))
        self.evidence("report@1")
        self.step("deliver", "--ref", "report@1", "--request-id", "d")
        self.assertEqual([p.name for p in (self.root / "output").iterdir()], ["report.csv"])
        before = self.b.read_bytes()
        self.b.write_text("changed")
        check = self.step("finish", "--check", "--delivery", "d", expected=1)
        self.assertIn("support@1", str(check["gaps"]))
        self.b.write_bytes(before)
        final = self.step("finish", "--delivery", "d")
        self.assertEqual(final["deliver"], ["report@1"])
        self.assertEqual(final["acceptance_versions"], ["report@1", "support@1"])
