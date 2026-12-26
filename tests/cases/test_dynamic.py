from pathlib import Path
from tempfile import TemporaryDirectory

from . import IsolatedHome
from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime
from .test_catalog import BASIC
from .test_protocol import assign, start


class Dynamic(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        folder = self.library / "team"
        folder.mkdir(parents=True)
        (folder / "ARCHITECTURE.md").write_text("自主交付")
        self.runtime = Runtime(self.root)

    def instance(self, **settings):
        return start(self.runtime, "team", {**BASIC, **settings})

    def test_file_contents_stay_with_host(self):
        import json

        path = "artifacts/清单-v1.md"
        text = "不进入任何业务回执" * 600
        for backend in ("file", "sqlite"):
            project = self.root / backend
            project.mkdir()
            runtime = Runtime(project, config={"storage": {"backend": backend}})
            long_default = {"type": "string", "default": text}
            definition = {**BASIC, "business": {"清单": long_default}}
            version = runtime.architectures("team")["version"]
            with self.assertRaises(InvalidRequest) as refused:
                runtime.compile("team", definition=definition, version=version)
            self.assertEqual(refused.exception.feedback["field"], "definition.business.清单.default")
            for check in (True, False):
                with self.assertRaises(InvalidRequest):
                    start(runtime, "team", definition, check=check)
                with self.assertRaises(InvalidRequest):
                    start(runtime, "team", BASIC, {"extra": [text]}, check=check)
            self.assertFalse(runtime.instances())
            item = start(runtime, "team", BASIC)
            token = assign(item, "finish", submission={"文件": {"type": "string"}})
            before = item._read()
            retry = ExecutionOptions(request_id="retry")
            for action in (lambda: item.memory(content=text),
                           lambda: item.propose({"business": {"name": "清单", "value": text}}),
                           lambda: item.propose({"kind": "work", "inputs": {"x": [1] * 2048}}),
                           lambda: item.submit(token, {"文件": text}, options=retry),
                           lambda: item.submit(token, control="block", reason=text)):
                with self.assertRaises(InvalidRequest) as refused:
                    action()
                error = refused.exception.feedback
                self.assertEqual(error["code"], "payload.too_large")
                self.assertIn("相对路径", error["hint"])
                self.assertNotIn(text[:50], str(error))
            self.assertEqual(item._read(), before)
            self.assertFalse((project / "artifacts").exists())
            target = project / path
            target.parent.mkdir()
            target.write_text(text)
            self.assertEqual(runtime.open(item.id).context()["resume"]["claim"], token)
            item.submit(token, {"文件": path}, options=retry)
            final = item.advance()
            self.assertEqual(final["delivered_results"]["R1"]["values"], {"文件": path})
            self.assertTrue(item.submit(token, {"文件": path}, options=retry)["reused"])
            self.assertNotIn(text[:50], json.dumps(item._read(), ensure_ascii=False))
            self.assertEqual(target.read_text(), text)

    def test_payload_limits_after_binding_and_defaults(self):
        from actrell.kernel.payload import check_payload

        check_payload("🎨" * 1024, "x")
        check_payload([0] * 2047, "x")
        with self.assertRaises(InvalidRequest):
            check_payload({"界" * 1025: 1}, "x")
        with self.assertRaises(InvalidRequest):
            self.instance(business={"清单": {"type": "array", "default": [0] * 2048}})
        fields = {key: {"type": "string"} for key in "abcde"}
        item = self.instance(business={"资料": {"type": "string", "default": "x" * 1000}},
                             kinds={"finish": {"submission": fields,
                                               "bind": {key: "business/资料" for key in fields}}})
        token = assign(item, "finish")
        with self.assertRaises(InvalidRequest) as error:
            item.submit(token, {})
        self.assertEqual(error.exception.feedback["code"], "payload.too_large")
        self.assertNotIn("template", error.exception.feedback)
        self.assertEqual(item.context()["resume"]["claim"], token)

    def test_resume_after_many_small_changes_uses_bounded_sections(self):
        from actrell.interaction import budget
        data = ["甲" * 700, "乙" * 700]
        item = start(self.runtime, "team", {**BASIC, "inputs": {"任务": {"type": "array"}}}, {"任务": data})
        for i in range(6):
            item.propose({"decision": {"name": str(i), "value": data, "reason": "通过"}})
        token = assign(item, "finish")
        view = item.context()
        self.assertEqual(view["resume"]["claim"], token)
        self.assertNotIn("inputs", view)
        self.assertEqual(item.context(view["truncated"]["inputs"]["ref"])["detail"]["任务"], data)
        self.assertLessEqual(budget.size(view["formal_decisions"]), budget.SUMMARY_SECTION)
        info = view["truncated"]["formal_decisions"]
        self.assertEqual(info["total"], 6)
        self.assertEqual(item.context(info["ref"])["detail"]["5"]["value"], data)

    def test_blocker_details_survive_summary_budget(self):
        item = self.instance()
        for i in range(3):
            token = assign(item, str(i))
            item.submit(token, control="block", reason="缺" * 900)
        view = item.context()
        self.assertEqual(len(view["resume_choices"]), 3)
        ref = view["truncated"]["blockers"]["ref"]
        self.assertEqual(item.context(ref)["detail"]["W3"], "缺" * 900)

    def test_business_history(self):
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.root, config={"storage": {"backend": backend, "path": backend}})
            item = start(runtime, "team", {**BASIC, "permissions": {"business": ["A"]}})
            proposal = {"name": "方向", "schema": {"type": "object"}, "value": {"组": ["A"]}}
            with self.assertRaises(InvalidRequest):
                item.propose({"business": proposal})
            proposal["by"] = "A"
            item.propose({"business": proposal}, options=ExecutionOptions(check=True))
            self.assertFalse(item.context("business")["detail"])
            item.propose({"business": proposal})
            item.memory(content="自由记录")
            item = runtime.open(item.id)
            with self.assertRaises(InvalidRequest):
                item.propose({"business": {**proposal, "value": 0, "version": 1}})
            item.propose({"business": {**proposal, "value": {}, "version": 1}})
            self.assertEqual(item.context("H2")["detail"]["before"]["value"], {"组": ["A"]})
            self.assertEqual(item.context("business")["detail"]["方向"]["version"], 2)

    def test_budgeted_business_and_automatic_fields(self):
        from actrell.interaction import budget
        text = '单据"\n🎨' * 200
        spec = {"type": "string"}
        item = self.instance(business={"材料": {**spec, "default": text},
                                       "确认": {"type": "boolean", "default": False}},
                             kinds={"finish": {"submission": {"原件": spec, "摘要": spec},
                                               "bind": {"原件": "business/材料"}}})
        state = item.context()
        self.assertLessEqual(budget.size(state["business"]), 1200)
        self.assertIs(state["business"]["确认"]["value"], False)
        ref = state["business"]["材料"]["ref"]
        self.assertEqual(state["truncated"]["business"]["refs"], [ref])
        detail = item.context(ref)["detail"]
        self.assertEqual(detail["value"], text)
        self.assertTrue(detail["default_is_value"])
        self.assertNotIn("default", detail["schema"])
        auto = state["forms"]["work"]["automatic"]["finish"]
        self.assertEqual(auto["declared"], ["摘要"])
        self.assertEqual(auto["versions"][ref], 1)
        update = item.propose({"business": {"name": "材料", "value": "已更新", "version": 1}})
        self.assertEqual(update["business"]["value"], "已更新")
        self.assertEqual(item.context()["business"]["材料"]["version"], 2)
        self.assertNotIn("schema", update["business"])
        item.propose({"kind": "finish", "objective": "汇总"})
        self.assertEqual(item.advance()["next"], "claim")
        job = item.claim()["works"][0]
        self.assertEqual(job["business_versions"], {"材料": 2})
        self.assertEqual(job["template"], {"摘要": "<string>"})
        self.assertEqual(item.submit(job["claim"], {"摘要": "完成"})["result"]["values"]["原件"], "已更新")

    def test_declared_submission_conflict_repairs_to_executable_proposal(self):
        item = self.instance(kinds={"finish": {"submission": {"短文": {"type": "string", "maxLength": 80}}}})
        proposal = item.context()["forms"]["work"]["template"]
        self.assertEqual(proposal["kind"], "finish")
        proposal.update(objective="整理", submission={"短文": {"type": "string"}, "路径": {"type": "string"}})
        with self.assertRaises(InvalidRequest) as refused:
            item.propose(proposal)
        repaired = refused.exception.feedback["template"]
        self.assertEqual(repaired["submission"], {"路径": {"type": "string"}})
        item.propose(repaired)
        item.advance()
        job = item.claim()["works"][0]
        self.assertEqual(job["submission_schema"]["properties"]["短文"]["maxLength"], 80)
        token = job["claim"]
        blocked = item.submit(token, control="block", reason="缺材料")
        self.assertEqual(blocked["claim"], token)
        self.assertEqual(item.context()["next"], "resume")
        self.assertNotIn("submission_schema", blocked)
        resumed = item.submit(token, control="resume")
        self.assertEqual(resumed["template"], job["template"])
        self.assertEqual(item.context()["next"], "submit")

    def test_change_review_rechecks_version(self):
        item = self.instance(roles={"审核": {"duties": "独立判断"}}, approvals={"business": "审核"})
        data = {"business": {"name": "方向", "value": "new", "by": "A"}}
        for _ in range(2):
            self.assertIn("pending", item.propose(data))
        candidate = item.advance()["claimable"][0]
        self.assertEqual(candidate["approval"], "business")
        self.assertEqual(candidate["exclude"], ["A"])
        self.assertEqual(item.claim(by="A")["works"], [])
        first, second = item.claim(by="B")["works"]
        approved = {"approved": True, "reason": "ok"}
        self.assertFalse(item.context("business")["detail"])
        item.submit(first["claim"], approved)
        with self.assertRaisesRegex(InvalidRequest, "version"):
            item.submit(second["claim"], approved)
        item.submit(second["claim"], {"approved": False, "reason": "expired"})
        self.assertEqual(item.context("H1")["detail"]["reviewer"], "B")

    def test_role_authority_and_revoke(self):
        item = self.instance(roles={"CEO": {"duties": "管理", "mutable": ["affiliation"]}},
                             dynamic_roles=True, revoke_claims=True)
        with self.assertRaises(InvalidRequest):
            item.propose({"role": {"name": "CEO", "version": 1, "status": "retired"}})
        item.propose({"role": {"name": "CEO", "version": 1, "affiliation": "董事会"}})
        item.propose({"role": {"name": "研究", "duties": "探索"}})
        token = assign(item, "探索", role="研究")
        note = item.memory(content="接续探索")["memory_id"]
        self.assertEqual(item.context(memory_id=note)["resume"]["claim"], token)
        item.propose({"role": {"name": "研究", "status": "paused", "version": 1}})
        self.assertNotIn("resume", item.context(memory_id=note))
        with self.assertRaises(InvalidState):
            item.submit(token, {})
        item.propose({"role": {"name": "研究", "status": "active", "version": 2}})
        self.assertEqual(item.context("roles")["detail"]["研究"]["version"], 3)

    def test_type_and_resources(self):
        item = self.instance(permissions={"resource": True}, parallel=3, ceiling=4, limits={"survey": 2})
        item.propose({"work_type": {"name": "survey", "submission": {"count": {"type": "integer"}}}})
        for _ in range(3):
            item.propose({"kind": "survey", "objective": "sample"})
        item.advance()
        first, second = item.claim()["works"]
        limited = item.context()
        self.assertEqual(limited["ready"], [])
        self.assertEqual(limited["blockers"]["W3"]["code"], "work.capacity")
        item.propose({"work_type": {"name": "survey", "version": 1, "submission": {"notes": {"type": "string"}}}})
        with self.assertRaises(InvalidRequest):
            item.propose({"resource": {"limit": 5, "reason": "test"}})
        item.propose({"resource": {"limit": 1, "reason": "adjust"}})
        item.submit(first["claim"], {"count": 1})
        self.assertEqual(item.claim()["works"], [])
        item.submit(second["claim"], {"count": 2})
        self.assertEqual(item.context()["claimable"][0]["work_id"], "W3")
        last = item.claim()["works"][0]
        self.assertEqual(last["type_version"], 2)
        item.submit(last["claim"], {"notes": "ok"})
        item.propose({"work_type": {"name": "survey", "version": 2, "status": "retired"}})
        with self.assertRaises(InvalidRequest):
            item.propose({"kind": "survey", "objective": "sample"})

    def test_obligation_lifecycle(self):
        item = self.instance()
        item.propose({"obligation": {"name": "核对", "reason": "存在争议", "review": True,
                                     "submission": {"结论": {"type": "string"}}}})
        item.propose({"kind": "draft", "objective": "初稿", "depends_on": ["obligation/核对"]})
        with self.assertRaisesRegex(InvalidRequest, "circular"):
            item.propose({"obligation": {"name": "核对", "action": "assign", "version": 1,
                                         "works": ["W1"], "reason": "loop"}})
        item.submit(assign(item, "check"), control="cancel")
        self.assertIn("obligation/核对 · pending", [g["message"] for g in item.advance()["gaps"]])
        item.submit(assign(item, "new", "A"), {})
        data = {"name": "核对", "action": "satisfy", "version": 1, "results": ["R1"], "reason": "已查明"}
        with self.assertRaises(InvalidRequest):
            item.propose({"obligation": data})
        item.propose({"obligation": {**data, "judgment": {"结论": "ok"}}})
        item.advance()
        self.assertFalse(item.claim(by="A")["works"])
        review = item.claim(by="B")["works"][0]
        item.submit(review["claim"], {"approved": True, "reason": "同意"})
        item.advance()
        self.assertEqual(item.claim()["works"][0]["work_id"], "W1")

    def test_decisions_and_withdrawal(self):
        item = self.instance(permissions={"withdraw": ["leader"]})
        item.submit(assign(item, "analysis"), {})
        item.propose({"decision": {"name": "方向", "value": "A", "reason": "缩小范围", "basis": ["R1"]}})
        item.propose({"obligation": {"name": "B", "reason": "发现问题"}})
        data = {"name": "B", "version": 1, "action": "withdraw", "reason": "改变方向", "by": "leader"}
        with self.assertRaises(InvalidRequest):
            item.propose({"obligation": data})
        data["basis"] = ["R1"]
        with self.assertRaises(InvalidRequest):
            item.propose({"obligation": {**data, "by": "guest"}})
        item.propose({"obligation": data})
        self.assertEqual(item.context("H3")["detail"]["after"]["status"], "withdrawn")

    def test_open_multi_delivery(self):
        item = start(self.runtime, "team", {"goal": "自由", "basis": ["交付"], "rules": ["自主"]})
        self.assertFalse(item.advance()["completed"])
        item.submit(assign(item, "a"), {})
        for ref, category in (("W1", "works"), ("R1", "results")):
            self.assertEqual(item.context(ref)["detail"], item.context(f"{category}/{ref}")["detail"])
        item.propose({"delivery": {"results": ["R1"], "rationale": "first"}})
        item.submit(assign(item, "b"), {})
        self.assertFalse(item.advance()["completed"])
        proposal = {"results": ["R1", "R2"], "rationale": "已汇合", "version": 2}
        item.propose({"delivery": proposal})
        self.assertTrue(item.advance(options=ExecutionOptions(check=True))["would_complete"])
        self.assertFalse(item.context()["sealed"])
        result = self.runtime.open(item.id).advance()
        self.assertTrue(result["completed"])
        self.assertEqual(result["deliverables"], ["R1", "R2"])
        self.assertEqual(result["deliverables"], result["delivery"]["results"])
        self.assertEqual(result["delivery"]["rationale"], "已汇合")

    def test_replacement_and_branch_rework(self):
        item = self.instance(kinds={"a": {"key": "$participant", "replace": True}}, completion={})
        item.submit(assign(item, "a"), {})
        item.submit(assign(item, "b", materials=["R1"]), {})
        item.propose({"obligation": {"name": "audit", "reason": "test"}})
        item.propose({"obligation": {"name": "audit", "reason": "valid", "action": "satisfy",
                                     "version": 1, "results": ["R2"]}})
        item.propose({"delivery": {"results": ["R2"], "rationale": "candidate"}})
        item.submit(assign(item, "a"), {})
        self.assertFalse(item.context()["delivery"]["valid"])
        self.assertIn("obligation/audit · supplement", [g["message"] for g in item.advance()["gaps"]])
        with self.assertRaisesRegex(InvalidRequest, "stale"):
            item.propose({"delivery": {"version": 2, "results": ["R2"], "rationale": "rejected"}})

    def test_fixed_replan_and_optional_disposal(self):
        item = self.instance(completion={"final": "finish", "optional": ["experiment"]})
        token = assign(item, "finish")
        other = assign(item, "new")
        with self.assertRaises(InvalidRequest):
            item.submit(token, {})
        item.submit(other, {})
        with self.assertRaises(InvalidRequest):
            item.propose({"delivery": {"results": ["R1"], "rationale": "early"}})
        assign(item, "experiment")
        item.submit(token, {})
        self.assertTrue(item.advance()["completed"])
        self.assertEqual(item.context("W3")["detail"]["status"], "cancelled")

    def test_correct_definition_reopen_and_paging(self):
        item = self.instance()
        info = self.runtime.architectures("team")
        self.assertEqual(info["definition_revision"], 1)
        revised = {"goal": "新方向", "basis": ["交付"], "rules": ["自主"]}
        key = self.runtime.compile("team", definition=revised, version=info["version"])["definition_id"]
        self.assertTrue(self.runtime.activate("team", definition_id=key, check=True)["check"])
        self.runtime.definitions("team", select=key, expected_revision=1)
        new = self.runtime.activate("team")
        with self.assertRaises(InvalidRequest):
            self.runtime.definitions("team", select=key, expected_revision=1)
        self.assertEqual(self.runtime.open(item.id).context()["goal"], "交付")
        self.assertEqual(self.runtime.activate("team").context()["goal"], "新方向")
        ref = "contracts/propose/decision"
        self.assertIn(ref, new.context()["operations"])
        self.assertNotIn("contracts/propose/resource", new.context()["operations"])
        with self.assertRaises(InvalidRequest):
            new.context("contracts/propose/resource")
        template = new.context(ref)["detail"]["template"]
        for i in range(22):
            template["decision"]["name"] = str(i)
            new.propose(template)
        self.assertEqual(new.context("history")["next_offset"], 20)
        self.assertEqual(len(new.context("history", offset=20)["detail"]), 2)
        self.assertEqual(new.context("decision/21")["detail"]["version"], 1)

    def test_sparse_definition_and_callback_views(self):
        path = self.library / "team/constraints.py"
        path.write_text('''
from actrell import ConstraintViolation

def validate_change(ctx):
    assert not hasattr(ctx, "memory")
    assert not ctx.business
    assert ctx.proposed_business["组织"].get("负责人") == "A"

def validate_delivery(ctx):
    if not ctx.business:
        raise ConstraintViolation("results", "尚未登记组织")
''')
        self.runtime.trust("team", version=self.runtime.architectures("team")["version"])
        item = self.instance(kinds={}, completion={})
        item.submit(assign(item, "task"), {})
        delivery = {"delivery": {"results": ["R1"], "rationale": "ready"}}
        with self.assertRaises(InvalidRequest):
            item.propose(delivery)
        item.propose({"business": {"name": "组织", "value": {"负责人": "A"}}})
        with self.assertRaises(InvalidState):
            item.propose(delivery)
        self.assertIsNone(item.context()["delivery"])

    def test_bind_current_business_before_claim(self):
        item = self.instance(business={"方向": {"type": "string"}}, kinds={}, completion={})
        self.assertIn("缺少 business/方向", [g["message"] for g in item.advance()["gaps"]])
        item.propose({"business": {"name": "方向", "value": "a"}})
        item.propose({"work_type": {"name": "plan", "submission": {"topic": {"type": "string"}},
                                    "bind": {"topic": "business/方向"}}})
        item.propose({"kind": "plan", "objective": "start"})
        item.propose({"business": {"name": "方向", "value": "b", "version": 1}})
        item.advance()
        work = item.claim()["works"][0]
        self.assertEqual(work["business_versions"], {"方向": 2})
        self.assertEqual(work["template"], {})
        item.propose({"business": {"name": "方向", "value": "c", "version": 2}})
        with self.assertRaises(InvalidRequest) as caught:
            item.submit(work["claim"], {})
        self.assertEqual(caught.exception.category, "stale_reference")
        item.submit(work["claim"], control="cancel")
        result = item.submit(assign(item, "plan"), {})["result"]
        self.assertEqual(result["values"], {"topic": "c"})

    def test_obligation_judgment_references(self):
        item = self.instance(kinds={"sample": {"key": "$participant", "replace": True}}, completion={})
        item.submit(assign(item, "sample"), {})
        item.submit(assign(item, "summary"), {})
        item.propose({"obligation": {"name": "trace", "reason": "check",
                                     "submission": {"source": {"type": "reference"}}}})
        item.propose({"obligation": {"name": "trace", "reason": "ok", "version": 1,
                                     "action": "satisfy", "results": ["R2"], "judgment": {"source": "R1"}}})
        item.submit(assign(item, "sample"), {})
        self.assertEqual(item.context("obligation/trace")["detail"]["status"], "supplement")

    def test_dynamic_role_preserves_mandatory_fields(self):
        role = {"duties": "work", "mutable": ["submission"], "submission": {"x": {"type": "string"}}}
        item = self.instance(roles={"member": role})
        item.propose({"role": {"name": "member", "version": 1, "submission": {"y": {"type": "integer"}}}})
        token = assign(item, "test", role="member")
        with self.assertRaisesRegex(InvalidRequest, "x: required"):
            item.submit(token, {"y": 3})
        item.submit(token, {"x": "hello", "y": 3})

    def test_proposal_correction_and_delivery_approval(self):
        item = self.instance(kinds={}, completion={}, roles={"chair": {"duties": "approve"}},
                             approvals={"delivery": "chair"})
        with self.assertRaises(InvalidRequest) as invalid:
            item.propose({"business": {"name": "value", "value": 1}, "reason": "reason"})
        self.assertEqual(invalid.exception.code, "proposal.shape")
        item.submit(assign(item, "analysis"), {})
        proposal = {"delivery": {"results": ["R1"], "rationale": "ok"}}
        item.propose(proposal)
        item.advance()
        token = item.claim(by="chair")["works"][0]["claim"]
        item.propose({"business": {"name": "value", "value": 1}})
        with self.assertRaisesRegex(InvalidRequest, "delivery changed"):
            item.submit(token, {"approved": True, "reason": "ok"})
        item.submit(token, {"approved": False, "reason": "recheck"})
        item.propose(proposal)
        item.advance()
        token = item.claim(by="chair")["works"][0]["claim"]
        item.submit(token, {"approved": True, "reason": "ok"})
        self.assertTrue(item.advance()["completed"])

    def test_use_discovered_judgment_template(self):
        item = self.instance(kinds={}, completion={})
        item.submit(assign(item, "analysis"), {})
        item.propose({"obligation": {"name": "simple", "reason": "audit"}})
        item.propose({"obligation": {"name": "typed", "reason": "audit",
                                     "submission": {"count": {"type": "integer"}}}})
        forms = item.context("contracts/propose/obligation")["detail"]["satisfy_templates"]
        for name in ("simple", "typed"):
            data = forms[name]["obligation"]
            data.update(results=["R1"], reason="verified")
            if name == "typed":
                self.assertEqual(data["judgment"], {"count": "<integer>"})
                data["judgment"]["count"] = 1
            else:
                self.assertNotIn("judgment", data)
                with self.assertRaises(InvalidRequest) as rejected:
                    item.propose({"obligation": {**data, "judgment": {"approved": True}}})
                self.assertEqual(rejected.exception.code, "obligation.judgment_not_declared")
                self.assertEqual(rejected.exception.violation["ref"], "obligation/simple")
                self.assertEqual(rejected.exception.feedback["template"], forms[name])
            item.propose(forms[name])
        self.assertFalse(item.context()["obligations"])

    def test_replacement_can_build_on_its_own_predecessor(self):
        item = self.instance(kinds={"draft": {"key": "$participant", "replace": True}}, completion={})
        item.submit(assign(item, "draft"), {})
        item.submit(assign(item, "dependent", materials=["R1"]), {})
        item.submit(assign(item, "draft", depends_on=["W1"]), {})
        current = item.context("state")["detail"]["current"]
        self.assertEqual(current["draft"], {"host": "R3"})
        self.assertEqual(current["dependent"], {})
        self.assertEqual(item.context("R3")["detail"]["replaces"], "R1")
