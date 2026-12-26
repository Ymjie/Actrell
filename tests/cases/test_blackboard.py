"""The installed default must work through the same public forms on both stores."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime
from actrell.tools import call_tool

from . import IsolatedHome


class Blackboard(IsolatedHome):
    def board(self, backend):
        runtime = Runtime(self.home / backend, config={"storage": {"backend": backend}})
        return runtime.open(runtime.start(inputs={"task": "复核"})["instance_id"])

    def test_default_forms_and_repair(self):
        for backend in ("file", "sqlite"):
            root = self.home / backend
            self.assertEqual(set(call_tool("actrell_start", {}, project=root)), {"inputs", "fill"})
            item = self.board(backend)
            state = call_tool("actrell_read", {"instance_id": item.id}, project=root)
            self.assertTrue({"architecture", "definition_id", "original", "code"}.isdisjoint(state))
            self.assertTrue({"relate", "resolve", "link"}.isdisjoint(state["actions"]))
            params = {"instance_id": item.id, "action": "fact",
                      "values": {"id": "a/b", "text": "观察", "source": "实测"}}
            error = call_tool("actrell_act", params, project=root)
            self.assertEqual(error["template"], {"text": "观察", "source": "实测"})
            self.assertIn("id", error["fill"])
            params["values"] = dict(error["template"], id="a")
            self.assertEqual(call_tool("actrell_act", params, project=root)["result"]["ref"], "fact/a")
            self.assertIn("link", item.act("reason", {"id": "a", "text": "判断"})["actions"])
            view = item.read("action/link")
            self.assertIn("version", view["optional"]["link"])
            self.assertIn("source", view["fill"]["link"])

    def test_trace_cycles_and_revisions(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            for key in ("a", "b", "c"):
                item.act("reason", {"id": key, "text": key})
            for key in ("a", "b"):
                item.act("fact", {"id": key, "text": key, "source": "记录"})
            item.act("relate", {"source": "fact/a", "target": "fact/b", "relation": "对照"})
            item.act("relate", {"source": "reason/a", "target": "reason/b", "relation": "支持"})
            item.act("relate", {"source": "reason/b", "target": "reason/a", "relation": "支持"})
            edge = {"source": "reason/b", "target": "reason/c", "relation": "质疑"}
            item.act("relate", edge)
            item.act("post", {"id": "N", "question": "依据？"})
            final = {"basis": ["reason/a", "reason/c"], "result": "完成"}
            with self.assertRaises(InvalidRequest) as cycle:
                item.act("finish", final)
            self.assertEqual(len(cycle.exception.violation["parameters"]["gaps"]), 3)
            link = {"source": "fact/a", "target": "reason/a", "evidence": "观察"}
            item.act("link", link)
            with self.assertRaises(InvalidRequest) as challenge:
                item.act("finish", final)
            self.assertEqual(len(challenge.exception.violation["parameters"]["gaps"]), 2)
            item.act("relate", dict(edge, version=1, relation="支持"))
            with self.assertRaises(InvalidRequest):
                item.act("finish", final)
            answer = {"id": "N", "version": 1, "basis": "reason/c", "answer": "已核实"}
            receipt = item.act("resolve", answer)
            self.assertTrue(item.act("finish", final, options=ExecutionOptions(check=True))["would_complete"])
            update = {"id": "a", "text": "更正", "source": "新记录", "version": 1}
            item.act("fact", update, options=ExecutionOptions(check=True))
            self.assertEqual(item.read("fact/a")["detail"]["version"], 1)
            self.assertEqual(item.act("fact", update)["result"]["reopened"], 1)
            item = Runtime(self.home / backend).open(item.id)
            changed = item.read("edges", since=receipt["revision"], limit=1)["detail"]
            self.assertEqual(changed["next_offset"], 1)
            self.assertTrue(changed["items"][0]["stale"])
            self.assertEqual(item.read("note/N")["detail"]["version"], 3)
            self.assertEqual(len(item.read(since=receipt["revision"])["observation"]["edits"]["items"]), 1)
            with self.assertRaises(InvalidRequest):
                item.act("resolve", dict(answer, version=3))
            item.act("link", dict(link, version=1, evidence="更正"))
            item.act("resolve", dict(answer, version=3))
            self.assertEqual(item.act("reason", {"id": "b", "text": "修订", "version": 1})["result"]["reopened"], 1)
            with self.assertRaises(InvalidRequest):
                item.act("finish", final)
            item.act("relate", {"source": "reason/a", "target": "reason/b", "relation": "支持", "version": 1})
            item.act("relate", dict(edge, version=2, relation="支持"))
            item.act("resolve", dict(answer, version=5))
            self.assertTrue(item.act("finish", final)["completed"])
            self.assertEqual(item.read()["delivery"], final)
            self.assertTrue((item.directory / "blackboard.sqlite").is_file())
            with self.assertRaises(InvalidState):
                item.act("link", link)

    def test_interruption_between_the_two_commits(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            target = ("actrell.storage.file.FileTransaction" if backend == "file"
                      else "actrell.storage.sqlite.SQLiteTransaction")
            with patch(target + ".commit", side_effect=OSError("interrupt")), self.assertRaises(OSError):
                item.act("fact", {"id": "a", "source": "原始记录", "text": "材料"})
            item = Runtime(self.home / backend).open(item.id)
            interrupted = item.read()
            self.assertEqual(interrupted["interrupted"], "fact")
            with self.assertRaises(InvalidState):
                item.act("reason", {"id": "b", "text": "判断"})
            result = item.act("retry")
            self.assertEqual(result["request_id"], interrupted["request_id"])
            self.assertEqual(result["revision"], 2)
            self.assertEqual(len(item.read("edits")["detail"]["items"]), 1)

    def test_same_node_concurrent_updates(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            item.act("fact", {"id": "a", "source": "原始记录", "text": "初稿"})

            def write(index, item=item):
                try:
                    item.act("fact", {"id": "a", "source": "原始记录", "text": str(index), "version": 1})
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
                item.act("reason", {"id": "B", "text": "判断"})

        with patch.object(SQLiteTransaction, "commit", interleave):
            item.act("fact", {"id": "A", "source": "原始记录", "text": "材料"})
        self.assertEqual(item.read()["interrupted"], "reason")
        self.assertEqual(item.act("retry")["revision"], 3)
        self.assertEqual(len(item.read("edits")["detail"]["items"]), 2)
