"""Optional organization semantics exercised through 7.0 actions."""

from actrell import InvalidRequest, Runtime

from . import IsolatedHome


class Teams(IsolatedHome):
    def setUp(self):
        super().setUp()
        path = self.library / "group"
        path.mkdir(parents=True)
        (path / "ARCHITECTURE.md").write_text("自主组织")
        self.runtime = Runtime(self.home / "project")

    def create(self, **options):
        definition = {"goal": "自主组织", "team": {"open": True, **options}}
        created = self.runtime.start("group", {}, version=self.runtime.start("group")["version"],
                                     definition=definition)
        return self.runtime.open(created["instance_id"])

    @staticmethod
    def submit(item, work, **values):
        action = "submit/" + work
        form = item.read()["actions"][action]
        form["values"] = values
        return item.act(action, form)

    def test_single_agent_review_and_late_claim(self):
        with self.assertRaisesRegex(InvalidRequest, "team.completion"):
            self.runtime.start("group", {}, version=self.runtime.start("group")["version"],
                               definition={"goal": "交付", "team": {}, "finish": {}})
        item = self.create()
        result = item.act("assign", {"kind": "note", "objective": "核算", "review": True,
                                     "submission": {"count": {"type": "integer"}}})
        old = result["actions"]["submit/W1"]
        old["values"]["count"] = 1
        item.act("control/W1", {"claim": old["claim"], "control": "release"})
        item.act("take/W1")
        with self.assertRaises(InvalidRequest):
            item.act("submit/W1", old)
        with self.assertRaises(InvalidRequest) as rejected:
            self.submit(item, "W1", count="1")
        self.assertEqual(rejected.exception.field, "values.count")
        view = self.submit(item, "W1", count=1)
        self.assertEqual(view["result"]["outcome"], "pending_review")
        item.act("take/W2")
        self.submit(item, "W2", approved=True, reason="复算相同")
        done = item.act("finish", {"results": ["R1"], "rationale": "核实"})
        self.assertEqual(done["delivery"]["values"]["R1"], {"count": 1})

    def test_explicit_independence_and_fixed_delivery(self):
        self.install_fixture("research-brief")
        question = "余量"
        created = self.runtime.start("research-brief", {"topic": "库存", "questions": [question]})
        item = self.runtime.open(created["instance_id"])
        with self.assertRaises(InvalidRequest):
            item.act("assign", {"kind": "brief", "objective": "提前交付"})
        item.act("assign", {"kind": "research", "objective": question, "review": True, "participant": "甲"})
        self.submit(item, "W1", question=question, answer="8", evidence=[{"source": "记录", "content": "8箱"}])
        with self.assertRaises(InvalidRequest):
            item.act("take/W2", {"participant": "甲"})
        item.act("take/W2", {"participant": "乙"})
        self.submit(item, "W2", approved=True, reason="记录一致")
        item.act("assign", {"kind": "brief", "objective": "交付"})
        self.submit(item, "W3", report="8箱", rationale="完整", citations=["R1"])
        self.assertFalse(item.read().get("completed"))
        self.assertEqual(item.act("finish")["delivery"]["results"], ["R3"])

    def test_review_guidance_and_fresh_context(self):
        item = self.create(roles={"会计": {"duties": "核算", "participants": ["陈"]}})
        params = {"kind": "核对", "role": "会计", "objective": "核对库存", "review": True,
                  "distinct": True, "submission": {"note": {"type": "string"}}}
        with self.assertRaisesRegex(InvalidRequest, "角色名"):
            item.act("assign", {**params, "reviewer": "李"})
        item.act("assign", params)
        note = "盘点记录" * 200
        submitted = self.submit(item, "W1", note=note)
        self.assertEqual(str(submitted).count(note), 1)
        review = item.read()["team"]["active"][-1]
        self.assertEqual(review["target_values"], {"note": note})
        self.assertEqual(review["exclude"], ["陈"])
        item.act("take/W2", {"participant": "李"})
        self.submit(item, "W2", approved=True, reason="核实")
        self.assertTrue(item.act("finish", {"results": ["R1"], "rationale": "盘点一致"})["completed"])

    def test_dynamic_authority_membership_and_limits(self):
        item = self.create(dynamic_roles=True, parallel=1, permissions={"role": ["甲", "乙"]})
        role = {"name": "统计", "duties": "计数", "participants": ["甲", "乙"]}
        with self.assertRaises(InvalidRequest):
            item.act("role", {**role, "participant": "丙"})
        item.act("role", {**role, "participant": "甲"})
        values = {"kind": "count", "role": "统计", "objective": "计数"}
        item.act("assign", values)
        with self.assertRaises(InvalidRequest):
            item.act("take/W1", {"participant": "丙"})
        view = item.act("take/W1", {"participant": "乙"})
        claim = view["actions"]["submit/W1"]["claim"]
        item.act("control/W1", {"claim": claim, "control": "block", "reason": "等材料"})
        view = item.act("assign", values)
        self.assertNotIn("take/W2", view["actions"])
        item.act("control/W1", {"claim": claim, "control": "resume"})
        self.assertIn("take/W2", self.submit(item, "W1")["actions"])

    def test_approval_before_explicit_confirmation(self):
        with self.assertRaisesRegex(InvalidRequest, "approvals.delivery"):
            self.create(roles={"组长": {"duties": "交付", "participants": ["甲"]}},
                        permissions={"delivery": ["甲"]}, approvals={"delivery": "组长"})
        item = self.create(roles={"审查": {"duties": "核验", "participants": ["甲", "乙"]}},
                           permissions={"delivery": ["甲"]}, approvals={"delivery": "审查"})
        self.assertIsNone(item.read("delivery")["detail"]["candidate"])
        self.assertEqual(item.read("role/审查")["detail"]["duties"], "核验")
        item.act("assign", {"kind": "note", "objective": "核实"})
        self.submit(item, "W1")
        item.act("delivery", {"results": ["R1"], "rationale": "完成"})
        with self.assertRaises(InvalidRequest):
            item.act("take/W2", {"participant": "甲"})
        item.act("take/W2")
        self.submit(item, "W2", approved=True, reason="已核实")
        self.assertTrue(item.act("finish")["completed"])

    def test_architecture_checks_team_candidate_before_seal(self):
        (self.library / "group" / "architecture.py").write_text('''
def evaluate(ctx):
    if ctx.action == "finish":
        key, = ctx.team["delivery"]["results"]
        value = ctx.team["results"][key]["values"]["count"]
        if value != ctx.inputs["total"] - ctx.inputs["used"]:
            return ["库存不平"]
    return []
''')
        version = self.runtime.start("group")["version"]
        self.runtime.trust("group", version=version)
        created = self.runtime.start("group", {"total": 391, "used": 123}, version=version,
                                     definition={"goal": "核对", "team": {"open": True}})
        item = self.runtime.open(created["instance_id"])
        params = {"kind": "count", "objective": "核对", "submission": {"count": {"type": "integer"}}}
        item.act("assign", params)
        self.submit(item, "W1", count=368)
        with self.assertRaises(InvalidRequest) as failure:
            item.act("finish", {"results": ["R1"], "rationale": "初核"})
        self.assertEqual(failure.exception.violation["parameters"]["gaps"], ["库存不平"])
        self.assertIsNone(item.read("delivery")["detail"]["candidate"])
        item.act("assign", params)
        self.submit(item, "W2", count=268)
        self.assertTrue(item.act("finish", {"results": ["R2"], "rationale": "复算"})["completed"])

    def test_replacement_invalidates_dependent_obligation(self):
        item = self.create(kinds={"note": {"submission": {"key": {"type": "string"}},
                                           "key": "key", "replace": True}})
        note = {"kind": "note", "objective": "更新"}
        item.act("assign", note)
        item.act("assign", {"kind": "evaluate", "objective": "评价", "depends_on": ["W1"]})
        self.submit(item, "W1", key="甲")
        item.act("take/W2")
        self.submit(item, "W2")
        item.act("obligation", {"name": "验收", "reason": "原文要求"})
        item.act("obligation", {"name": "验收", "version": 1, "reason": "通过", "results": ["R2"], "action": "satisfy"})
        item.act("assign", note)
        view = self.submit(item, "W3", key="甲")
        self.assertEqual(view["team"]["current"], ["R3"])
        self.assertEqual(item.read("obligations")["detail"]["items"]["验收"]["status"], "supplement")
        with self.assertRaises(InvalidRequest):
            item.act("finish", {"results": ["R2"], "rationale": "完成"})

    def test_business_binding_rechecked(self):
        item = self.create(business={"size": {"type": "integer", "default": 2}},
                           kinds={"cost": {"submission": {"quantity": {"type": "integer"}},
                                           "bind": {"quantity": "business/size"}}})
        item.act("assign", {"kind": "cost", "objective": "估价"})
        item.act("business", {"name": "size", "version": 1, "value": 3})
        with self.assertRaises(InvalidRequest) as rejected:
            self.submit(item, "W1")
        self.assertEqual(rejected.exception.code, "binding.stale")
