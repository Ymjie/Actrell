"""The reference architecture uses the same public forms on both stores."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime
from actrell.tools import call_tool

from . import IsolatedHome, seal


class Blackboard(IsolatedHome):
    def board(self, backend):
        runtime = Runtime(self.home / backend, config={"storage": {"backend": backend}})
        item = runtime.open(runtime.start("builtin/blackboard", {"task": "复核"})["instance_id"])
        view = item.read()
        self.assertTrue({"提交进展", "调整方向"} <= view["actions"].keys())
        available = set(view["actions"])
        self.assertTrue(available.isdisjoint({"post", "fact", "reason", "relate", "link", "resolve"}))
        self.assertEqual(item.read("note/root")["detail"]["question"], "复核")
        return item

    def test_explicit_forms_and_repair(self):
        for backend in ("file", "sqlite"):
            root = self.home / backend
            guide = call_tool("actrell_start", {"name": "builtin/blackboard"}, project=root)
            self.assertEqual(set(guide["inputs"]), {"task"})
            item = self.board(backend)
            state = call_tool("actrell_read", {"instance_id": item.id}, project=root)
            self.assertTrue({"architecture", "definition_id", "original", "code"}.isdisjoint(state))
            self.assertTrue({"relate", "resolve", "link"}.isdisjoint(state["actions"]))
            params = {"view_id": state["view_id"], "action": "fact",
                      "values": {"id": "a/b", "text": "观察", "source": "实测"}}
            error = call_tool("actrell_act", params, project=root)
            self.assertEqual(error["code"], "action.unavailable")
            with self.assertRaises(InvalidRequest):
                item.read("action/fact")
            with self.assertRaises(InvalidRequest) as rejected:
                item.maintain("fact", params["values"])
            error = rejected.exception.violation["parameters"]
            self.assertEqual(error["values"], {"text": "观察", "source": "实测"})
            self.assertIn("id", error["need"])
            params["values"] = dict(error["values"], id="a")
            self.assertEqual(item.maintain("fact", params["values"])["result"]["ref"], "fact/a")
            item.maintain("fact", {"id": "b", "text": "样本", "source": "实测"})
            item.maintain("relate", {"source": "fact/a", "target": "fact/b", "relation": "对照"})
            item.maintain("reason", {"id": "a", "text": "判断"})
            fields = item.maintain()["maintenance"]["link"]
            self.assertFalse(fields["version"]["required"])
            self.assertTrue(fields["source"]["required"])
            self.assertTrue(item.read("events")["detail"]["items"]["2"]["maintenance"])

    def blocked(self, item, final):
        state = item.read()
        self.assertNotIn("finish", state["actions"])
        self.assertTrue(state["gaps"])
        with self.assertRaises(InvalidRequest) as missing:
            item.read("action/finish")
        self.assertEqual(missing.exception.code, "finish.incomplete")
        self.assertEqual(missing.exception.violation["parameters"]["gaps"], state["gaps"])
        for check in (True, False):
            with self.assertRaises(InvalidRequest) as failure:
                seal(item, final, check=check)
            self.assertEqual(failure.exception.code, "finish.incomplete")
        self.assertEqual(dict(item.read(), view_id=state["view_id"]), state)

    def test_hypothesis_first_then_branch_and_backfill(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            item.maintain("reason", {"id": "end", "text": "可能下降"})
            self.assertEqual(item.read("agenda")["detail"]["items"][0]["ref"], "reason/end")
            item.maintain("post", {"id": "compare", "question": "可比吗？"})
            item.maintain("post", {"id": "units", "parent": "compare", "question": "单位一致吗？"})
            item.maintain("reason", {"id": "mean", "text": "同单位均值可比", "task": "units"})
            item.maintain("relate", {"source": "reason/mean", "target": "reason/end", "relation": "支持"})
            item.maintain("fact", {"id": "a", "text": "均值 3", "source": "甲", "task": "units"})
            item.maintain("link", {"source": "fact/a", "target": "reason/mean", "evidence": "基线单位"})
            item.maintain("fact", {"id": "b", "text": "均值 2", "source": "乙"})
            item.maintain("fact", {"id": "c", "text": "其他数据", "source": "丙"})
            item = Runtime(self.home / backend).open(item.id)
            detail = item.read("note/units")["detail"]
            self.assertEqual(detail["parent"], "compare")
            self.assertEqual([n["ref"] for n in detail["nodes"]["items"]], ["fact/a", "reason/mean"])
            self.assertEqual({row["ref"] for row in item.read("agenda")["detail"]["items"]},
                             {"fact/b", "fact/c"})
            final = {"judgment_refs": ["reason/end"], "result": "同口径下降"}
            self.blocked(item, final)
            linked = item.maintain("link", {"source": "fact/b", "target": "reason/mean", "evidence": "复核单位"})
            comparison = item.read("agenda")["detail"]["items"][0]
            self.assertEqual((comparison["ref"], comparison["target"]), ("fact/a", "fact/b"))
            self.assertTrue(any("可比吗" in gap for gap in linked["gaps"]))
            self.blocked(item, final)
            item.maintain("relate", {"source": "fact/a", "target": "fact/b", "relation": "同口径比较"})
            self.assertEqual([t["ref"] for t in item.read("agenda")["detail"]["items"]], ["fact/c"])
            answer = {"id": "root", "basis": "reason/end", "answer": "下降", "version": 1}
            item.maintain("resolve", answer)
            self.blocked(item, final)
            for key in ("compare", "units"):
                item.maintain("resolve", dict(answer, id=key, basis="reason/mean", answer="同单位"))
            self.assertIn("finish", item.read()["actions"])
            item.maintain("reason", {"id": "alt", "text": "取样范围或不同"})
            challenge = {"source": "reason/alt", "target": "reason/end", "relation": "质疑"}
            item.maintain("relate", challenge, options=ExecutionOptions(check=True))
            self.assertIn("finish", item.read()["actions"])
            review = item.maintain("relate", challenge)["result"]["review"]
            self.assertEqual(item.maintain("relate", dict(challenge, version=1))["result"]["review"], review)
            self.assertEqual(len(item.read("board")["detail"]["items"]), 4)
            self.blocked(item, final)
            item.maintain("resolve", dict(answer, id=review, answer="适用范围仅限样本"))
            item.maintain("resolve", dict(answer, version=3))
            self.assertTrue(seal(item, final)["completed"])

    def test_direct_link_and_unrelated_proof_cannot_seal(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            for key in ("old", "new"):
                item.maintain("fact", {"id": key, "text": key, "source": "实测"})
            item.maintain("relate", {"source": "fact/old", "target": "fact/new", "relation": "比较"})
            item.maintain("reason", {"id": "calc", "text": "复算"})
            item.maintain("link", {"source": "fact/old", "target": "reason/calc", "evidence": "基线"})
            final = {"result": "比较结果", "judgment_refs": ["reason/calc"]}
            with self.assertRaises(InvalidRequest) as error:
                seal(item, final)
            self.assertEqual(error.exception.code, "finish.incomplete")
            self.assertNotIn("resolve", item.read()["actions"])
            item.maintain("reason", {"id": "end", "text": "结论"})
            item.maintain("relate", {"source": "reason/calc", "target": "reason/end", "relation": "支持"})
            item.maintain("resolve", {"id": "root", "version": 1, "answer": "已核", "basis": "reason/end"})
            with self.assertRaises(InvalidRequest):
                seal(item, final)
            item.maintain("fact", {"id": "new", "text": "重测", "source": "更正", "version": 1})
            self.assertIsNone(item.read("note/root")["detail"]["answer"])
            self.blocked(item, dict(final, judgment_refs=["reason/end"]))

    def test_trace_cycles_and_revisions(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            final = {"judgment_refs": ["reason/c"], "result": "完成"}
            with self.assertRaises(InvalidRequest):
                seal(item, final)
            for key in ("a", "b", "c"):
                item.maintain("fact", {"id": key, "text": key, "source": "记录"})
            self.assertEqual(item.read("agenda", limit=1)["detail"]["next_offset"], 1)
            with self.assertRaises(InvalidRequest):
                seal(item, final)
            pair = {"source": "fact/a", "target": "fact/b", "relation": "对照"}
            item.maintain("relate", pair)
            for key in ("a", "b", "c"):
                item.maintain("reason", {"id": key, "text": key})
            link = {"source": "fact/a", "target": "reason/a", "evidence": "观察"}
            first = {"source": "reason/a", "target": "reason/b", "relation": "支持"}
            item.maintain("relate", first)
            item.maintain("relate", {"source": "reason/b", "target": "reason/a", "relation": "支持"})
            with self.assertRaises(InvalidRequest) as error:
                seal(item, final)
            self.assertEqual(error.exception.code, "finish.incomplete")
            self.assertNotIn("resolve", item.read()["actions"])
            item.maintain("link", link)
            edge = {"source": "reason/b", "target": "reason/c", "relation": "质疑"}
            review = item.maintain("relate", edge)["result"]["review"]
            self.assertEqual([r["ref"] for r in item.read("conclusions")["detail"]["items"]], ["reason/b"])
            answer = {"id": "root", "version": 1, "basis": "reason/c", "answer": "已核实"}
            for ref in ("fact/a", "reason/a", "reason/c"):
                with self.assertRaises(InvalidRequest):
                    item.maintain("resolve", dict(answer, basis=ref))
            item.maintain("relate", dict(edge, version=1, relation="支持"))
            self.blocked(item, final)
            item.maintain("resolve", answer)
            self.blocked(item, final)
            review_answer = dict(answer, id=review)
            receipt = item.maintain("resolve", review_answer)
            self.assertIn("finish", receipt["actions"])
            self.assertEqual([r["ref"] for r in item.read("confirmed")["detail"]["items"]], final["judgment_refs"])
            self.assertEqual(item.read("conclusions", limit=1)["detail"]["next_offset"], 1)
            self.assertEqual(item.read("confirmed")["detail"]["items"][0]["ref"], "reason/c")
            with self.assertRaises(InvalidRequest):
                seal(item, dict(final, judgment_refs=["reason/c", "reason/b"]))
            self.assertTrue(seal(item, final, check=True)["would_complete"])
            update = {"id": "a", "text": "更正", "source": "新记录", "version": 1}
            item.maintain("fact", update, options=ExecutionOptions(check=True))
            self.assertEqual(item.read("fact/a")["detail"]["version"], 1)
            self.assertEqual(item.maintain("fact", update)["result"]["reopened"], 2)
            item = Runtime(self.home / backend).open(item.id)
            changed = item.read("edges", since=receipt["revision"], limit=1)["detail"]
            self.assertEqual(changed["next_offset"], 1)
            self.assertTrue(changed["items"][0]["stale"])
            self.assertEqual(item.read("agenda")["detail"]["items"][0]["task"], "重核关系")
            self.assertEqual(item.read("note/root")["detail"]["version"], 3)
            self.assertEqual(item.read("confirmed")["detail"]["items"], [])
            self.assertEqual(len(item.read(since=receipt["revision"])["observation"]["edits"]["items"]), 1)
            with self.assertRaises(InvalidRequest):
                item.maintain("resolve", dict(answer, version=3))
            self.blocked(item, final)
            item.maintain("relate", dict(pair, version=1))
            self.blocked(item, final)
            item.maintain("link", dict(link, version=1, evidence="更正"))
            item.maintain("resolve", dict(answer, version=3))
            self.assertEqual(item.maintain("reason", {"id": "b", "text": "修订", "version": 1})["result"]["reopened"], 1)
            with self.assertRaises(InvalidRequest):
                seal(item, final)
            item.maintain("relate", {"source": "reason/a", "target": "reason/b", "relation": "支持", "version": 1})
            item.maintain("relate", dict(edge, version=2, relation="支持"))
            item.maintain("resolve", dict(answer, version=5))
            item.maintain("resolve", dict(review_answer, version=3))
            self.assertTrue(seal(item, final)["completed"])
            self.assertEqual(item.read()["delivery"], final)
            self.assertTrue((item.directory / "blackboard.sqlite").is_file())
            with self.assertRaises(InvalidState):
                item.maintain("link", link)

    def test_interruption_between_the_two_commits(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            target = ("actrell.storage.file.FileTransaction" if backend == "file"
                      else "actrell.storage.sqlite.SQLiteTransaction")
            with patch(target + ".commit", side_effect=OSError("interrupt")), self.assertRaises(OSError):
                item.maintain("fact", {"id": "a", "source": "原始记录", "text": "材料"})
            item = Runtime(self.home / backend).open(item.id)
            interrupted = item.read()
            self.assertEqual(interrupted["interrupted"], "fact")
            with self.assertRaises(InvalidState):
                item.maintain("reason", {"id": "b", "text": "判断"})
            result = item.act("retry", options=ExecutionOptions(view_id=interrupted["view_id"]))
            self.assertNotIn("request_id", result)
            self.assertEqual(result["revision"], 2)
            self.assertEqual(len(item.read("edits")["detail"]["items"]), 1)

    def test_same_node_concurrent_updates(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            item.maintain("fact", {"id": "a", "source": "原始记录", "text": "初稿"})

            def write(index, item=item):
                try:
                    item.maintain("fact", {"id": "a", "source": "原始记录", "text": str(index), "version": 1})
                    return True
                except InvalidRequest as error:
                    self.assertEqual(error.code, "board.conflict")
                    return False

            with ThreadPoolExecutor(4) as pool:
                self.assertEqual(sum(pool.map(write, range(4))), 1)
            self.assertEqual(item.read("fact/a")["detail"]["version"], 2)

    def test_sqlite_commit_cleanup_preserves_interrupted_successor(self):
        from actrell.storage.sqlite import SQLiteTransaction

        item = self.board("sqlite")
        commit = SQLiteTransaction.commit

        def interleave(tx, key, receipt):
            commit(tx, key, receipt)
            # The next writer acquires the released SQLite lock before cleanup.
            with patch.object(SQLiteTransaction, "commit", side_effect=OSError), self.assertRaises(OSError):
                item.maintain("fact", {"id": "B", "text": "判断", "source": "记录"})

        with patch.object(SQLiteTransaction, "commit", interleave):
            item.maintain("fact", {"id": "A", "source": "原始记录", "text": "材料"})
        self.assertEqual(item.read()["interrupted"], "fact")
        self.assertEqual(item.act("retry", options=ExecutionOptions(view_id=item.read()["view_id"]))["revision"], 3)
        self.assertEqual(len(item.read("edits")["detail"]["items"]), 2)
