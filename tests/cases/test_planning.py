"""Public business operations should suffice for exploration, recovery and delivery."""

from actrell import ExecutionOptions, InvalidRequest, Runtime

from . import IsolatedHome, seal


class Planning(IsolatedHome):
    def boards(self):
        for backend in ("file", "sqlite"):
            self.project = self.home / backend
            runtime = Runtime(self.project, config={"storage": {"backend": backend}})
            view = runtime.start("builtin/blackboard", {"task": "还能借几台相机？"})
            self.board = runtime.open(view["instance_id"])
            yield self.board

    def submit(self, action, **values):
        opts = ExecutionOptions(view_id=self.board.read()["view_id"])
        return self.board.act(action, values, options=opts)["result"]

    def branch(self, question, priority="中", **values):
        row = {"问题": question, "优先级": priority, "理由": "影响借出数", **values}
        return self.submit("提交进展", 后续问题=[row])["后续问题"][0]

    def record(self, text, source, **values):
        return self.submit("提交进展", 发现=[{"内容": text, "来源": source, **values}])["发现"][0]

    def respond(self, task, *refs):
        row = {"问题": task, "结论": "47 台", "引用": list(refs),
               "依据": "库表中可借一栏" if len(refs) == 1 else "库存 50 减去借出 3"}
        return self.submit("提交进展", 判断=row)["判断"][0]

    def test_direct_correction_challenge_and_derived_delivery(self):
        for board in self.boards():
            self.submit("提交进展", 假设={"内容": "全部可用"})
            first = self.record("可借 47", "表 A")
            result = self.respond("Q1", first)
            self.assertIn("finish", board.read()["actions"])
            review = self.submit("提交进展", 假设={"内容": "可能含未还", "质疑": result})["复核"]
            self.assertNotIn("finish", board.read()["actions"])
            self.assertEqual(board.read()["observation"]["pending"][0]["id"], review)
            corrected = self.record("库存 50", "表 A 修订", 修订=first)
            outstanding = self.record("未归还 3", "出借表")
            with self.assertRaises(InvalidRequest):
                self.respond("Q1", first + "@1")
            with self.assertRaises(InvalidRequest):
                self.submit("提交进展", 判断={"类型": "直接", "结论": "47", "依据": "相减", "引用": [corrected, outstanding]})
            self.respond(review, corrected, outstanding)
            self.respond("Q1", corrected, outstanding)
            self.assertIn("finish", board.read()["actions"])
            self.record("未还 3 台", "新表", 修订=outstanding)
            self.assertEqual(len(board.read()["observation"]["pending"]), 2)
            self.assertNotIn("finish", board.read()["actions"])

    def test_dynamic_order_dependency_and_local_replay(self):
        for board in self.boards():
            low = self.branch("查镜头", "低")
            high = self.branch("查库表", "高", 必要=True)
            child = self.branch("出借条件", "高", 必要=True, 上级=high, 依赖=[high])
            self.assertEqual(board.read("board")["detail"]["items"][0]["id"], high)
            self.assertEqual(board.read(child)["detail"]["调度"], "等待")
            for changes in ({"状态": "跟进", "依赖": [child]}, {"状态": "放弃"}):
                with self.assertRaises(InvalidRequest):
                    self.submit("调整方向", 问题=high, 优先级="低", 理由="改道", **changes)
            stale_view = board.read()["view_id"]
            token = self.record("可借 47", "盘点", 问题=high)
            action = "调整方向"
            prior = board.read()["view_id"]
            params = dict(问题=low, 状态="暂缓", 优先级="低", 理由="不影响本次出借")
            self.respond(high, token)
            self.assertEqual(board.read(child)["detail"]["调度"], "可办理")
            opts = ExecutionOptions(view_id=prior)
            board.act(action, params, options=opts)
            self.assertTrue(board.act(action, params, options=opts)["reused"])
            with self.assertRaises(InvalidRequest) as rejected:
                board.act(action, params, options=ExecutionOptions(view_id=stale_view))
            self.assertEqual(rejected.exception.code, "reference.stale")
            self.respond(child, token)
            self.respond("Q1", token)
            self.assertIn("finish", board.read()["actions"])
            self.submit("调整方向", 问题=high, 状态="跟进", 优先级="中", 理由="再查一次")
            resumed = Runtime(self.project).open(board.id)
            self.assertEqual(resumed.read(child)["detail"]["调度"], "等待")
            self.assertNotIn("finish", resumed.read()["actions"])
            self.submit(action, 问题=low, 状态="跟进", 优先级="高", 理由="先查镜头")
            self.submit(action, 问题=low, 状态="放弃", 优先级="低", 理由="另有镜头")
            self.respond(high, token)
            self.respond(child, token)
            self.assertTrue(seal(resumed, {"result": "47 台"})["completed"])

    def test_pinned_evidence_reopens_direct_answer(self):
        for board in self.boards():
            raw = self.record("可借 47", "登记簿")
            branch = self.branch("核对登记簿", 引用=[raw])
            self.respond("Q1", raw)
            self.assertTrue(seal(board, {"result": "47"}, check=True)["would_complete"])
            self.record("可借 48", "新登记簿", 修订=raw)
            self.assertIsNone(board.read("Q1")["detail"]["回答"])
            self.assertEqual(board.read(branch)["detail"]["状态"], "重新核实")
            self.assertNotIn("finish", board.read()["actions"])

    def test_inference_can_include_a_verified_branch(self):
        for board in self.boards():
            branch = self.branch("已借出数量")
            first = self.record("总数 50", "库存表")
            second = self.record("借出 3", "借出表")
            hypothesis = self.submit("提交进展", 假设={"内容": "还有三台未归还"})["假设"]
            with self.assertRaises(InvalidRequest):
                self.respond("Q1", first, second, hypothesis)
            result = self.submit("提交进展", 判断={"问题": branch, "结论": "3 台", "依据": "借出表明示", "引用": [second]})["判断"][0]
            root = self.respond("Q1", first, second, result)
            form = {"result": "47 台", "judgment_refs": [root, result]}
            self.assertTrue(seal(board, form, check=True)["would_complete"])
            self.submit("调整方向", 问题=branch, 优先级="高", 状态="跟进", 理由="查归还情况")
            self.assertEqual(board.read("Q1")["detail"]["调度"], "等待")
            self.assertNotIn("finish", board.read()["actions"])

    def test_derive_from_current_judgments_and_replace_only_inferred_dependencies(self):
        for board in self.boards():
            branch = self.branch("整箱数量")
            check = self.branch("核对库位")
            record = self.record("每箱八台，四箱", "库表")
            self.respond(check, record)
            self.submit("调整方向", 问题="Q1", 依赖=[check], 状态="跟进", 优先级="高", 理由="限定库位")
            count = self.submit("提交进展", 判断={"问题": branch, "结论": "32 台", "依据": "4 × 8", "引用": [record]})["判断"][0]
            primary = self.submit("提交进展", 判断={"结论": "16 对", "依据": "32 ÷ 2", "引用": [count]})["判断"][0]
            self.submit("提交进展", 判断={"结论": "8 组", "依据": "每组两对", "引用": [primary]})
            self.assertEqual(len(board.read("Q1")["detail"]["依赖"]), 2)
            self.submit("调整方向", 问题=branch, 优先级="高", 状态="跟进", 理由="待复查")
            self.assertNotIn("finish", board.read()["actions"])
            with self.assertRaises(InvalidRequest):
                self.respond("Q1", primary)
            replacement = self.record("现场有 47 台", "复核单")
            self.respond("Q1", replacement)
            self.assertEqual([dep["id"] for dep in board.read("Q1")["detail"]["依赖"]], [check])
            self.assertIn("finish", board.read()["actions"])
            self.record("每箱八台，三箱", "更正", 修订=record)
            self.assertNotIn("finish", board.read()["actions"])

    def test_atomic_findings_and_local_versions(self):
        for board in self.boards():
            name = "提交进展"
            findings = [{"来源": "库表", "内容": "库存 50"}, {"来源": "借出表", "内容": "借出 3"}]
            conclusion = {"结论": "47", "依据": "库存减借出"}
            prior = board.read()["view_id"]
            params = dict(发现=findings, 判断=conclusion)
            board.act(name, params, options=ExecutionOptions(check=True, view_id=prior))
            with self.assertRaises(InvalidRequest):
                board.act(name, dict(params, 判断=dict(conclusion, 引用=["库表", "缺失"])), options=ExecutionOptions(view_id=prior))
            self.assertEqual(board.read("facts")["detail"]["items"], [])
            opts = ExecutionOptions(view_id=prior)
            result = board.act(name, params, options=opts)
            self.assertTrue(board.act(name, params, options=opts)["reused"])
            self.assertIn("finish", board.read()["actions"])
            first, second = result["result"]["发现"]
            self.assertEqual(board.read(first)["detail"]["内容"], "库存 50")
            self.submit(name, 发现=[{"来源": "库表", "内容": "备用库 10"}])
            with self.assertRaises(InvalidRequest) as error:
                self.submit(name, 判断=dict(conclusion, 引用=["库表", second]))
            self.assertEqual(error.exception.code, "reference.ambiguous")
            self.assertNotIn("template", error.exception.violation["parameters"])
            self.assertEqual(len(error.exception.violation["parameters"]["candidates"]), 2)
            self.submit(name, 发现=[{"来源": "清单", "内容": "新物品"}])
            prior = ExecutionOptions(view_id=board.read()["view_id"])
            stale = dict(判断=dict(conclusion, 引用=["清单"]))
            valid = dict(判断=dict(conclusion, 引用=[first, "借出表"]))
            self.submit(name, 发现=[{"来源": "清单", "内容": "清点完毕", "修订": "清单"}])
            with self.assertRaises(InvalidRequest) as error:
                board.act(name, stale, options=prior)
            self.assertEqual(error.exception.code, "reference.stale")
            latest = error.exception.violation["parameters"]["latest"]
            self.assertEqual(set(latest["actions"]), set(board.read()["actions"]))
            self.assertIn("提交进展", latest["actions"])
            board.act(name, valid, options=prior)
            self.submit(name, 发现=[{"来源": "新库表", "内容": "51", "修订": first}])
            with self.assertRaises(InvalidRequest) as error:
                self.submit(name, 判断=dict(conclusion, 引用=[first + "@1", second]))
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
            pending = board.read()["observation"]["pending"]
            self.assertEqual(next(item for item in pending if item["id"] == task["id"])["criteria"], rule)
            self.assertEqual(tasks["交接"]["dependencies"][0]["state"], "等待材料")
            judgment = {"问题": "借出几台", "结论": "未借出", "依据": "签收数为零"}
            finding = {"来源": "签收单", "内容": "签收 0 台", "值": 0}
            for change in ({"值": False}, {"状态": "待核实"}, {"来源": "口头"}):
                with self.assertRaises(InvalidRequest) as invalid:
                    self.submit(name, 发现=[{**finding, **change}], 判断=judgment)
                self.assertEqual(invalid.exception.field, "判断.引用")
            self.submit(name, 发现=[finding], 判断=judgment)
            self.assertEqual(board.read(task["id"])["detail"]["状态"], "已核实")
            self.submit("调整方向", 问题=task["id"], 状态="跟进", 优先级="高", 理由="签收单已作废",
                        条件=dict(rule, 来源="复核单"))
            self.assertEqual(board.read(tasks["交接"]["id"])["detail"]["调度"], "等待")
            with self.assertRaises(InvalidRequest):
                self.submit(name, 判断=dict(judgment, 引用=["签收单"]))
            self.assertEqual(board.read("edits")["detail"]["items"][-1]["payload"]["理由"], "签收单已作废")

    def test_stage_survives_resume_until_affected(self):
        for board in self.boards():
            stage = {"结论": "先借两台", "条件": "预留待维修的两台"}
            finding = {"内容": "4 台，可能有 2 台待修", "来源": "借出表", "状态": "待核实"}
            self.submit("调整方向", 问题="Q1", 理由="等待检修单", 状态="等待材料", 优先级="高")
            result = self.submit("提交进展", 发现=[finding], 阶段成果=stage)
            self.assertIn("还能借几台相机？", result["stage"]["待核实"])
            resumed = Runtime(self.project).open(board.id)
            self.assertNotIn("finish", resumed.read()["actions"])
            self.record("镜头 3 个", "镜头库")
            self.assertEqual(resumed.read()["observation"]["stage"]["状态"], "当前")
            self.submit("提交进展", 发现=[{"内容": "可借4台", "来源": "检修单", "修订": "借出表"}],
                        判断={"结论": "4 台", "依据": "检修单明示"})
            self.assertEqual(resumed.read()["observation"]["stage"]["状态"], "重新核实")
            self.assertTrue(seal(resumed, {"result": "4 台"})["completed"])
            self.assertEqual(resumed.read("stages")["detail"]["items"][0]["结论"], stage["结论"])

    def test_independent_assessments_preserve_primary_and_local_evidence(self):
        for board in self.boards():
            fields = {"发现": [{"来源": "登记", "内容": "可借三台"}, {"来源": "抽检", "内容": "两台合格"}],
                      "判断": [{"结论": "两台通过抽检", "依据": "按抽检记录", "引用": ["抽检"]},
                             {"结论": "可借三台", "依据": "按登记量", "引用": ["登记"]}]}
            additional, primary = self.submit("提交进展", **fields)["判断"]
            self.assertEqual(board.read()["observation"]["主结论"]["引用"], primary)
            self.assertTrue(seal(board, {"result": "三台", "judgment_refs": [primary, additional]}, check=True)["would_complete"])
            self.submit("提交进展", 发现=[{"来源": "抽检", "内容": "三台合格", "修订": "抽检"}])
            self.assertIn("finish", board.read()["actions"])
            with self.assertRaises(InvalidRequest):
                seal(board, {"result": "三台", "judgment_refs": [primary, additional]})

    def test_simple_discovery_name_and_stage_with_optional_owner(self):
        for board in self.boards():
            choice = self.branch("盘点备用机", 条件={"说明": "签字盘点数", "来源": "清单", "类型": "整数"})
            material = self.record("备用机 0 台", "清单", 名称="备用", 值=0)
            judgment = self.submit("提交进展", 判断={"问题": choice, "结论": "0 台", "依据": "清单明示", "引用": ["备用"]})["判断"][0]
            self.submit("提交进展", 阶段成果={"结论": "暂无备用", "条件": "截至盘点日", "引用": [judgment]})
            self.record("1 台", "清单", 修订="备用", 值=1)
            self.assertEqual(board.read("stages")["detail"]["items"][0]["状态"], "重新核实")
            with self.assertRaises(InvalidRequest):
                board.read(material + "@1")

    def test_direct_delivery_and_one_record_inference(self):
        for board in self.boards():
            view = board.read()
            self.assertIn('ref', view['actions']['提交进展'])
            self.assertIn('fields', board.read('action/提交进展')['actions']['提交进展'])
            delivery = {'result': '修复并通过测试', 'artifacts': ['app.py', '测试记录.txt']}
            self.assertEqual(seal(board, delivery)['delivery'], delivery)
            self.assertEqual(board.read('Q1')['detail']['回答'], delivery['result'])
            self.assertEqual(board.read('facts')['detail']['items'], [])
        for board in self.boards():
            record = self.record('一箱八台，共四箱', '发货单')
            answer = self.submit('提交进展', 判断={'结论': '32台', '依据': '4 × 8', '引用': [record]})['判断'][0]
            steps = board.read(answer)['detail']['依据']
            self.assertEqual(board.read(steps[0])['detail']['内容'], '4 × 8')
            self.assertEqual(board.read(steps[0])['detail']['依据'], [record])
            self.record('一箱八台，共三箱', '更正', 修订=record)
            self.assertNotIn('finish', board.read()['actions'])
            self.submit('提交进展', 判断={'结论': '24台', '依据': '3 × 8', '引用': [record]})
            self.assertTrue(seal(board, {'result': '24台'})['completed'])

    def test_only_autonomous_requirements_can_be_withdrawn(self):
        for board in self.boards():
            must = self.branch('核对件数', 来源='用户要求')
            choice = self.branch('调查运费', 必要=True)
            dependent = self.branch('折扣', 依赖=[choice])
            changes = dict(优先级='低', 状态='放弃', 必要=False, 理由='改为自提')
            for question in (must, choice, 'Q1'):
                with self.assertRaises(InvalidRequest):
                    self.submit('调整方向', 问题=question, **changes)
            self.submit('调整方向', 问题=dependent, **changes)
            self.submit('调整方向', 问题=choice, **changes)
            self.assertFalse(board.read(choice)['detail']['必要'])
            self.assertEqual(board.read(choice)['detail']['理由'], '改为自提')
            self.assertNotIn('finish', board.read()['actions'])
            answer = self.respond(must, self.record('47台', '清单'))
            self.assertIn('finish', board.read()['actions'])
            review = self.submit('提交进展', 假设={'内容': '漏计', '质疑': answer})['复核']
            with self.assertRaises(InvalidRequest):
                self.submit('调整方向', 问题=review, **changes)
            self.assertEqual(board.read(review)['detail']['来源'], '质疑复核')
            self.assertNotIn('finish', board.read()['actions'])

    def test_view_cache_expiry_and_full_override(self):
        runtime = Runtime(self.home / "project")
        view = runtime.start('builtin/blackboard', {'task': '核实'})
        key = view['instance_id']
        params = {'假设': {'内容': '外部因素'}}
        first = runtime.act(view['view_id'], '提交进展', params)
        for label in ('提交进展', '调整方向'):
            card = first['actions'][label]
            self.assertEqual(card['same_fields'], list(view['actions'][label]['fields']))
            self.assertEqual(card['criteria'], view['actions'][label]['criteria'])
            self.assertEqual(runtime.read(view_id=first['view_id'], ref=card['ref'])['actions'][label]['fields'],
                             view['actions'][label]['fields'])
        full = runtime.act(first['view_id'], '提交进展', params, full=True)
        self.assertIn('rules', full)
        self.assertEqual(set(full['actions']), {'finish', '提交进展', '调整方向'})
        from actrell.runtime.views import remember
        instance = runtime.open(key)
        for i in range(64):
            remember(instance.directory, str(i), {'revision': i})
        self.assertTrue(runtime.act(view['view_id'], '提交进展', params)['reused'])
        with self.assertRaises(InvalidRequest) as expired:
            runtime.act(full['view_id'], '提交进展', params)
        self.assertEqual(expired.exception.code, 'view.expired')
        self.assertEqual(instance.read()['revision'], 3)

    def test_sealing_requires_current_view_containing_finish(self):
        for backend in ('file', 'sqlite'):
            r = Runtime(self.home / backend, config={'storage': {'backend': backend}})
            view = r.start('builtin/blackboard', {'task': '叫号'})
            key = view['instance_id']
            stale_view = r.read(key)["view_id"]
            for label in ('A', 'B'):
                old = view['view_id']
                view = r.act(old, '提交进展', {'发现': [{'内容': label, '来源': '叫号牌'}],
                             '判断': {'结论': label, '依据': '叫号牌明示'}})
            for observed, code in [(None, 'view.invalid'), (stale_view, 'intelligence.stale'),
                                   (r.read(key, 'action/提交进展')['view_id'], 'action.unavailable')]:
                with self.assertRaises(InvalidRequest) as error:
                    r.act(observed, 'finish', {'result': 'A'})
                self.assertEqual(error.exception.code, code)
            done = r.act(view['view_id'], 'finish', {'result': 'B'})
            self.assertTrue(done['completed'])
            self.assertTrue(r.act(view['view_id'], 'finish', {'result': 'B'})['reused'])
