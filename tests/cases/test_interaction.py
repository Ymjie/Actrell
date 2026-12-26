import ast
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from unittest.mock import patch

from . import IsolatedHome
from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime
from actrell.interaction.content import Guidance, ROOT
from actrell.interaction.presenter import Presenter


class ContentTests(unittest.TestCase):
    def test_guidance_validation_and_revision(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "interaction"
            shutil.copytree(ROOT / "guidance", root / "guidance")
            before = Guidance(root)
            path = root / "guidance/operations.md"
            text = path.read_text()
            path.write_text(text.replace("领取工作", "选择工作"))
            self.assertNotEqual(before.version, Guidance(root).version)
            for bad in (text + text, "", text.replace("{{intent}}", "{{missing}}"),
                        text + "[bad](missing.md)"):
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    Guidance(root)


class RenderingBoundary(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        path = self.library / "open/ARCHITECTURE.md"
        path.parent.mkdir(parents=True)
        path.write_text("交付")

    def start(self, backend):
        runtime = Runtime(self.root, config={"storage": {"backend": backend, "path": backend}})
        info = runtime.architectures("open")
        item = runtime.activate("open", version=info["version"],
                                definition={"goal": "交付", "rules": ["交付"], "basis": ["交付"]})
        item.propose({"kind": "a", "objective": "example", "submission": {"note": {"type": "string"}}})
        return runtime, item

    def test_raw_replay_with_revised_explanation(self):
        root = self.root / "interaction"
        shutil.copytree(ROOT / "guidance", root / "guidance")
        file = root / "guidance/operations.md"
        file.write_text(file.read_text().replace("按每份工作的 template", "改版后按 template"))
        for backend in ("file", "sqlite"):
            runtime, item = self.start(backend)
            original = runtime.architectures("open")
            before = ExecutionOptions(request_id="ready")
            claim = ExecutionOptions(request_id="take")
            initial = item.advance(options=before)
            first = item.claim(options=claim)
            with runtime._storage.transaction(item.id) as tx:
                self.assertNotIn("template", tx.receipt("take")["result"]["works"][0])
                raw = tx.receipt("ready")["result"]
                self.assertNotIn("operations", raw)
                self.assertEqual(raw["gaps"][0]["code"], "gap.active")
            item.submit(first["works"][0]["claim"], {"note": "ok"})
            item.propose({"delivery": {"results": ["R1"], "rationale": "done"}})
            final = item.advance()
            with patch("actrell.interaction.presenter.Guidance", return_value=Guidance(root)):
                reopened = Runtime(self.root, config=runtime.config)
            info = reopened.architectures("open")
            for field in ("version", "contract_version", "definition_revision", "definition_id"):
                self.assertEqual(info[field], original[field])
            self.assertNotEqual(info["interaction_version"], original["interaction_version"])
            item = reopened.open(item.id)
            old = item.advance(options=before)
            self.assertFalse(old["completed"])
            self.assertEqual(old["revision"], initial["revision"])
            self.assertEqual(old["active"], initial["active"])
            replay = item.claim(options=claim)
            self.assertTrue(replay["reused"])
            self.assertEqual(replay["works"], first["works"])
            self.assertIn("改版", replay["guidance"])
            self.assertIn("replay_notice", replay)
            self.assertEqual(item.context()["revision"], final["revision"])

    def test_candidate_and_authorized_proposal_templates(self):
        runtime = Runtime(self.root)
        info = runtime.compile("open")
        definition = {"goal": "交付", "rules": ["交付"], "basis": ["交付"], "dynamic_roles": True,
                      "permissions": {"role": ["主管"], "delivery": ["主管", "副手"]}}
        saved = runtime.compile("open", definition=definition, version=info["version"])
        key = saved["definition_id"]
        candidate = runtime.definitions("open", ref=key)
        self.assertEqual(saved["trial"], candidate["trial"])
        self.assertIn("activate user/open", candidate["trial"])
        self.assertIn(f"--definition-id {key} --trial", candidate["trial"])
        trial = runtime.activate("open", candidate["template"], definition_id=key, trial=True)
        role = trial.context("contracts/propose/role")["detail"]["template"]
        self.assertEqual(role["role"]["by"], "主管")
        role["role"]["name"] = "编辑"
        self.assertTrue(trial.propose(role)["accepted"])
        delivery = trial.context("contracts/propose/delivery")["detail"]
        self.assertEqual(delivery["template"]["delivery"]["by"], "<授权人>")
        self.assertEqual(delivery["authorized"], ["主管", "副手"])

    def test_repair_templates_follow_effective_contracts(self):
        _, item = self.start("file")
        for intent, invalid in (("business", {"business": {"name": "a"}, "by": "b"}),
                                ("work", {"work": {"kind": "a"}})):
            with self.assertRaises(InvalidRequest) as error:
                item.propose(invalid)
            form = item.context("contracts/propose/" + intent)["detail"]
            repaired = error.exception.feedback["template"]
            if intent == "business":
                form["template"][intent].update(name="a", by="b")
            else:
                form["template"]["kind"] = "a"
            self.assertEqual(repaired, form["template"])
        item.advance()
        ticket = item.claim()["works"][0]
        key = ExecutionOptions(request_id="send")
        for options in (key, ExecutionOptions(check=True), ExecutionOptions()):
            with self.assertRaises(InvalidRequest) as error:
                item.submit(ticket["claim"], {"note": 3}, options=options)
            self.assertEqual(error.exception.feedback["template"], ticket["template"])
            self.assertIn("--ref W1", error.exception.feedback["inspect"])
        item.submit(ticket["claim"], {"note": "ok"}, options=key)
        with self.assertRaises(InvalidState) as error:
            item.submit(ticket["claim"], {"note": 3}, options=ExecutionOptions(request_id="new"))
        self.assertEqual(error.exception.code, "claim.expired")
        self.assertNotIn("template", error.exception.feedback)

    def test_failure_after_successful_commit(self):
        runtime, item = self.start("file")
        item.advance()
        key = ExecutionOptions(request_id="claim")
        with patch.object(Presenter, "_view", side_effect=RuntimeError("broken view")):
            result = item.claim(options=key)
        self.assertTrue(result["accepted"])
        self.assertIn("broken view", result["interaction_error"])
        token = result["works"][0]["claim"]
        self.assertEqual(item.claim(options=key)["works"][0]["claim"], token)
        with patch("actrell.interaction.presenter.Guidance", side_effect=ValueError("missing guidance")):
            opened = Runtime(self.root, config=runtime.config).open(item.id)
            response = opened.submit(token, {"note": "ok"})
        self.assertEqual(response["interaction_error"], "missing guidance")
        self.assertEqual(item.context("R1")["detail"]["values"], {"note": "ok"})


class FrozenFacts(unittest.TestCase):
    def setUp(self):
        self.presenter = Presenter()

    def test_exact_character_budget(self):
        from actrell.interaction import budget
        row = {"x": "🎨" * (budget.DELIVERY - 8)}
        self.assertTrue(budget.fits(row, budget.DELIVERY))
        row["x"] += "中"
        self.assertFalse(budget.fits(row, budget.DELIVERY))

    def test_frozen_claim_and_delivery(self):
        raw = {"works": [{"work_id": "W2", "kind": "review", "claim": "c-example",
                          "target": "R1", "objective": "检查", "submission": {
                              "approved": {"required": True, "type": "boolean"}}}]}
        work = self.presenter.render("claim", raw)["works"][0]
        self.assertEqual(work["template"], {"approved": "<boolean>"})
        self.assertEqual(work["claim"], "c-example")
        self.assertNotIn("template", raw["works"][0])
        sealed = {"completed": True, "sealed": True, "deliverables": ["R1"], "active": [],
                  "delivery": {"valid": True, "results": ["R1"]}, "actions": ["context"],
                  "ready": [], "gaps": [], "intents": [], "blockers": {}}
        view = self.presenter.render("advance", sealed)
        self.assertEqual(view["deliverables"], ["R1"])
        self.assertEqual(view["operations"], [])

    def test_recovery_by_code(self):
        for code, parameters, fragment in (
            ("activation.inputs", {"inputs": {}}, "inputs"),
            ("proposal.shape", {"intent": "business"}, "顶层键 business"),
            ("proposal.shape", {"intent": "work"}, "kind"),
            ("role.binding", {"key": "role", "kind": "draft", "expected": "author"}, "role=author"),
            ("reference.stale", {}, "R7"),
            ("dependency.cycle", {}, "assign"),
            ("claim.expired", {"work_id": "W6"}, "--ref W6"),
        ):
            with self.subTest(code=code):
                error = InvalidRequest("opaque", code=code, ref="R7", **parameters)
                view = self.presenter.failure(error, "propose", instance="id")
                self.assertNotIn("interaction_error", view)
                self.assertIn(fragment, view["message"] + view["hint"] + view["inspect"])

    def test_dynamic_form_is_detached_and_uses_required_fields(self):
        row = {"version": 3, "name": "risk", "submission": {"checks": {"type": "array", "required": True,
               "items": {"type": "object", "fields": {"ok": {"type": "boolean", "required": True}}}}}}
        raw = {"detail": {"intent": "obligation", "operation": "propose", "fields": {},
                          "wrapper": "obligation", "pending": [row]}}
        form = self.presenter.render("context", raw, ref="contracts/propose/obligation")["detail"]
        data = form["satisfy_templates"]["risk"]["obligation"]
        self.assertEqual(data["judgment"], {"checks": [{"ok": "<boolean>"}]})
        self.assertEqual(data["version"], 3)
        self.assertIn("pending", raw["detail"])

    def test_context_priorities_and_invalidation(self):
        raw = {"active": [{"work_id": f"W{i}", "objective": "x" * 1000, "kind": "task", "status": "queued"} for i in range(100)],
               "gaps": [{"code": "gap.obligation", "ref": "obligation/late", "parameters": {"status": "pending"}}],
               "delivery": {"valid": False, "invalidated": {"code": "change.adopted", "ref": "R17"}},
               "ready": [], "blockers": {"W99": "missing data"}, "intents": ["delivery"], "actions": ["propose"],
               "inputs": {}, "rules": [], "roles": {}, "kinds": [], "completion": {}, "resources": {},
               "formal_decisions": {}, "business": {}, "changes": [], "recent": [], "history": []}
        view = self.presenter.render("advance", raw)
        self.assertLess(len(view["active"]), 100)
        self.assertEqual(view["blockers"]["W99"], "missing data")
        self.assertIn("obligation/late", view["gaps"][0]["message"])
        self.assertIn("R17", view["delivery"]["invalidated"]["message"])
        self.assertIn("contracts/propose/delivery", view["operations"])
        self.assertIsInstance(raw["delivery"]["invalidated"], dict)

    def test_kernel_dependency_boundary(self):
        for module in (ROOT.parent / "kernel").glob("*.py"):
            tree = ast.parse(module.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertLessEqual(node.level, 1, module)
                    self.assertNotIn("interaction", node.module or "", module)
                if isinstance(node, ast.Import):
                    self.assertFalse(any("interaction" in alias.name for alias in node.names), module)
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertNotRegex(node.value, r"--(ref|definition|by|control)|context ID|claim ID|submit ID", module)
