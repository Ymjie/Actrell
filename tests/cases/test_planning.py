"""Public business operations should suffice for exploration, recovery and delivery."""

from actrell import ExecutionOptions, InvalidRequest, Runtime

from . import IsolatedHome


class Planning(IsolatedHome):
    def boards(self):
        for backend in ("file", "sqlite"):
            self.project = self.home / backend
            runtime = Runtime(self.project, config={"storage": {"backend": backend}})
            view = runtime.start(inputs={"task": "还能借几台相机？"})
            self.board = runtime.open(view["instance_id"])
            yield self.board

    def form(self, action, **values):
        template = self.board.read("action/" + action)["actions"][action]
        return {**template, **values}

    def submit(self, action, **values):
        return self.board.act(action, self.form(action, **values))["result"]

    def branch(self, question, priority="中", **values):
        return self.submit("开辟方向", question=question, priority=priority, rationale="影响借出数", **values)["id"]

    def respond(self, task, *refs):
        kind = "直接" if len(refs) == 1 else "推导"
        return self.submit("回答/" + task, materials=list(refs), kind=kind,
                           answer="47 台", explanation="库表中可借一栏" if kind == "直接" else "库存 50 减去借出 3")

    def test_direct_correction_challenge_and_derived_delivery(self):
        for board in self.boards():
            self.submit("提出假设", text="全部可用")
            first = self.submit("记录发现", text="可借 47", source="表 A")["material"]
            result = self.respond("root", first)
            self.assertIn("finish", board.read()["actions"])
            review = self.submit("提出假设", text="可能含未还", challenge=result["judgment"])["review"]
            self.assertNotIn("finish", board.read()["actions"])
            self.assertEqual(next(key for key in board.read()["focus"] if key.startswith("回答/")), "回答/" + review)
            corrected = self.submit("记录发现", text="库存 50", source="表 A 修订", replace=first)["material"]
            outstanding = self.submit("记录发现", text="未归还 3", source="出借表")["material"]
            with self.assertRaises(InvalidRequest):
                self.respond("root", first)
            with self.assertRaises(InvalidRequest):
                self.submit("回答/root", kind="推导", answer="47", explanation="相减", materials=[corrected])
            self.respond(review, corrected, outstanding)
            self.respond("root", corrected, outstanding)
            self.assertIn("finish", board.read()["actions"])
            self.assertEqual(self.submit("记录发现", text="未还 3 台", source="新表", replace=outstanding)["reopened"], 2)
            self.assertNotIn("finish", board.read()["actions"])

    def test_dynamic_order_dependency_and_local_replay(self):
        for board in self.boards():
            low = self.branch("查镜头", "低")
            high = self.branch("查库表", "高", required=True)
            child = self.branch("出借条件", "高", required=True, parent=high, depends_on=[high])
            self.assertEqual(board.read("board")["detail"]["items"][0]["id"], high)
            self.assertEqual(board.read("note/" + child)["detail"]["status"], "等待")
            for changes in ({"status": "跟进", "depends_on": [child]}, {"status": "放弃"}):
                with self.assertRaises(InvalidRequest):
                    self.submit("调整/" + high, priority="低", rationale="改道", **changes)
            token = self.submit("记录发现", text="可借 47", source="盘点", task=high)["material"]
            action = "调整/" + low
            params = self.form(action, status="暂缓", priority="低", rationale="不影响本次出借")
            self.respond(high, token)
            self.assertEqual(board.read("note/" + child)["detail"]["status"], "可办理")
            opts = ExecutionOptions(request_id="pause")
            board.act(action, params, options=opts)
            self.assertTrue(board.act(action, params, options=opts)["reused"])
            with self.assertRaises(InvalidRequest) as rejected:
                board.act(action, params)
            self.assertEqual(rejected.exception.code, "intelligence.stale")
            self.respond(child, token)
            self.respond("root", token)
            self.assertIn("finish", board.read()["actions"])
            self.submit("调整/" + high, status="跟进", priority="中", rationale="再查一次")
            resumed = Runtime(self.project).open(board.id)
            self.assertEqual(resumed.read("note/" + child)["detail"]["status"], "等待")
            self.assertNotIn("finish", resumed.read()["actions"])
            self.submit(action, status="跟进", priority="高", rationale="先查镜头")
            self.submit(action, status="放弃", priority="低", rationale="另有镜头")
            self.respond(high, token)
            self.respond(child, token)
            self.assertTrue(resumed.act("finish", {"result": "47 台"})["completed"])

    def test_pinned_evidence_reopens_direct_answer(self):
        for board in self.boards():
            raw = self.submit("记录发现", text="可借 47", source="登记簿")["material"]
            branch = self.branch("核对登记簿", materials=[raw])
            self.respond("root", raw)
            self.assertTrue(board.act("finish", {"result": "47"}, options=ExecutionOptions(check=True))["would_complete"])
            self.submit("记录发现", text="可借 48", source="新登记簿", replace=raw)
            self.assertIsNone(board.read("note/root")["detail"]["answer"])
            self.assertEqual(board.read("note/" + branch)["detail"]["version"], 2)
            self.assertNotIn("finish", board.read()["actions"])

    def test_inference_can_include_a_verified_branch(self):
        for board in self.boards():
            branch = self.branch("已借出数量")
            first = self.submit("记录发现", text="总数 50", source="库存表")["material"]
            second = self.submit("记录发现", text="借出 3", source="借出表")["material"]
            hypothesis = self.submit("提出假设", text="还有三台未归还")["material"]
            with self.assertRaises(InvalidRequest):
                self.respond("root", first, second, hypothesis)
            result = self.submit("回答/" + branch, kind="直接", answer="3 台", explanation="借出表明示",
                                 materials=[second])
            root = self.respond("root", first, second, result["judgment"])
            form = {"result": "47 台", "basis": [root["judgment"], result["judgment"]]}
            self.assertTrue(board.act("finish", form, options=ExecutionOptions(check=True))["would_complete"])
            self.submit("调整/" + branch, priority="高", status="跟进", rationale="查归还情况")
            self.assertEqual(board.read("note/root")["detail"]["status"], "等待")
            self.assertNotIn("finish", board.read()["actions"])

    def test_atomic_findings_and_local_versions(self):
        for board in self.boards():
            name = "提交进展"
            findings = [{"来源": "库表", "内容": "库存 50"}, {"来源": "借出表", "内容": "借出 3"}]
            conclusion = {"结论": "47", "依据": "库存减借出"}
            params = self.form(name, 发现=findings, 判断=conclusion)
            board.act(name, params, options=ExecutionOptions(check=True))
            with self.assertRaises(InvalidRequest):
                board.act(name, dict(params, 判断=dict(conclusion, 引用=["库表", "缺失"])))
            self.assertEqual(board.read("facts")["detail"]["items"], [])
            opts = ExecutionOptions(request_id="batch")
            result = board.act(name, params, options=opts)
            self.assertTrue(board.act(name, params, options=opts)["reused"])
            self.assertIn("finish", result["actions"])
            first, second = result["result"]["发现"]
            self.assertEqual(board.read(first)["detail"]["内容"], "库存 50")
            self.submit(name, 发现=[{"来源": "库表", "内容": "备用库 10"}])
            with self.assertRaises(InvalidRequest) as error:
                self.submit(name, 判断=dict(conclusion, 引用=["库表", second]))
            self.assertEqual(error.exception.code, "reference.ambiguous")
            self.assertNotIn("template", error.exception.violation["parameters"])
            self.assertEqual(len(error.exception.violation["parameters"]["candidates"]), 2)
            self.submit(name, 发现=[{"来源": "清单", "内容": "新物品"}])
            stale = self.form(name, 判断=dict(conclusion, 引用=["清单"]))
            valid = self.form(name, 判断=dict(conclusion, 引用=[first, "借出表"]))
            self.submit(name, 发现=[{"来源": "清单", "内容": "清点完毕", "修订": "清单"}])
            with self.assertRaises(InvalidRequest) as error:
                board.act(name, stale)
            self.assertEqual(error.exception.code, "reference.stale")
            board.act(name, valid)
            self.submit(name, 发现=[{"来源": "新库表", "内容": "51", "修订": first}])
            with self.assertRaises(InvalidRequest) as error:
                self.submit(name, 判断=dict(conclusion, 引用=[first, second]))
            self.assertEqual(error.exception.code, "reference.stale")
            self.assertNotIn("finish", board.read()["actions"])

    def test_unknown_waits_for_typed_evidence_and_revision(self):
        for board in self.boards():
            name = "提交进展"
            rule = {"说明": "签收数", "来源": "签收单", "类型": "整数"}
            question = {"问题": "借出几台", "理由": "影响可借量", "必要": True, "条件": rule,
                        "初答": "目前未知", "状态": "等待材料"}
            self.submit(name, 后续问题=[question, {"问题": "交接", "理由": "补交", "依赖": ["借出几台"]}])
            tasks = {item["question"]: item for item in board.read("board")["detail"]["items"]}
            task = tasks["借出几台"]
            self.assertEqual((task["state"], task["answer"]), ("等待材料", "目前未知"))
            self.assertEqual(tasks["交接"]["dependencies"][0]["state"], "等待材料")
            judgment = {"问题": "借出几台", "结论": "未借出", "依据": "签收数为零"}
            finding = {"来源": "签收单", "内容": "签收 0 台", "值": 0}
            for change in ({"值": False}, {"状态": "待核实"}, {"来源": "口头"}):
                with self.assertRaises(InvalidRequest) as invalid:
                    self.submit(name, 发现=[{**finding, **change}], 判断=judgment)
                self.assertEqual(invalid.exception.field, "判断.引用")
            self.submit(name, 发现=[finding], 判断=judgment)
            self.assertEqual(board.read("note/" + task["id"])["detail"]["state"], "已核实")
            self.submit("调整/" + task["id"], status="跟进", priority="高", rationale="签收单已作废",
                        条件=dict(rule, 来源="复核单"))
            self.assertEqual(board.read("note/" + tasks["交接"]["id"])["detail"]["status"], "等待")
            with self.assertRaises(InvalidRequest):
                self.submit(name, 判断=dict(judgment, 引用=["签收单"]))
            self.assertEqual(board.read("edits")["detail"]["items"][-1]["payload"]["rationale"], "签收单已作废")

    def test_stage_survives_resume_until_affected(self):
        for board in self.boards():
            stage = {"结论": "先借两台", "条件": "预留待维修的两台"}
            finding = {"内容": "4 台，可能有 2 台待修", "来源": "借出表", "状态": "待核实"}
            result = self.submit("提交进展", 发现=[finding], 阶段成果=stage)
            self.assertIn("还能借几台相机？", result["stage"]["待核实"])
            resumed = Runtime(self.project).open(board.id)
            self.assertNotIn("finish", resumed.read()["actions"])
            self.submit("记录发现", text="镜头 3 个", source="镜头库")
            self.assertEqual(resumed.read()["observation"]["stage"]["状态"], "当前")
            self.submit("提交进展", 发现=[{"内容": "可借4台", "来源": "检修单", "修订": "借出表"}],
                        判断={"结论": "4 台", "依据": "检修单明示"})
            self.assertEqual(resumed.read()["observation"]["stage"]["状态"], "重新核实")
            self.assertTrue(resumed.act("finish", {"result": "4 台"})["completed"])
            self.assertEqual(resumed.read("stages")["detail"]["items"][0]["结论"], stage["结论"])

    def test_independent_assessments_preserve_primary_and_local_evidence(self):
        for board in self.boards():
            fields = {"发现": [{"来源": "登记", "内容": "可借三台"}, {"来源": "抽检", "内容": "两台合格"}],
                      "判断": {"结论": "可借三台", "依据": "按登记量", "引用": ["登记"]},
                      "其他判断": [{"结论": "两台通过抽检", "依据": "按抽检记录", "引用": ["抽检"]}]}
            additional, primary = self.submit("提交进展", **fields)["判断"]
            self.assertEqual(board.read()["observation"]["主结论"]["引用"], primary)
            self.assertTrue(board.act("finish", {"result": "三台", "basis": [primary, additional]},
                                      options=ExecutionOptions(check=True))["would_complete"])
            self.submit("提交进展", 发现=[{"来源": "抽检", "内容": "三台合格", "修订": "抽检"}])
            self.assertIn("finish", board.read()["actions"])
            with self.assertRaises(InvalidRequest):
                board.act("finish", {"result": "三台", "basis": [primary, additional]})

    def test_simple_discovery_name_and_stage_with_optional_owner(self):
        for board in self.boards():
            choice = self.branch("盘点备用机", 条件={"说明": "签字盘点数", "来源": "清单", "类型": "整数"})
            material = self.submit("记录发现", text="备用机 0 台", source="清单", 名称="备用", 值=0)["material"]
            judgment = self.submit("回答/" + choice, kind="直接", materials=["备用"], answer="0 台",
                                   explanation="清单明示")
            self.submit("提交进展", 阶段成果={"结论": "暂无备用", "条件": "截至盘点日", "引用": [judgment["judgment"]]})
            self.submit("记录发现", text="1 台", source="清单", replace="备用", 值=1)
            self.assertEqual(board.read("stages")["detail"]["items"][0]["状态"], "重新核实")
            with self.assertRaises(InvalidRequest):
                board.read(material)
