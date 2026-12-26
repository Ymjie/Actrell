"""Exercise the public runtime without any team or task abstractions."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from actrell import (
    ExecutionOptions,
    InvalidRequest,
    InvalidState,
    RequestConflict,
    RevisionConflict,
    Runtime,
)
from actrell.tools import call_tool, list_tools

from . import IsolatedHome


class Missions(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.source = self.library / "edit"
        self.source.mkdir(parents=True)
        (self.source / "ARCHITECTURE.md").write_text("修改稿件并说明理由")
        self.root = self.home / "project"
        self.runtime = Runtime(self.root)

    def test_zero_work_and_zero_records(self):
        preview = self.runtime.start("edit", {}, check=True)
        self.assertTrue(preview["check"])
        self.assertNotIn("instance_id", preview)
        self.assertEqual(self.runtime.instances(), [])
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.root / backend, config={"storage": {"backend": backend}})
            key = runtime.start("edit", {"稿件": "草稿"})["instance_id"]
            view = runtime.read(key)
            self.assertEqual(set(view["actions"]), {"record", "finish"})
            snapshot = runtime._storage.read(key)
            self.assertTrue({"roles", "works", "delivery", "team", "results"}.isdisjoint(snapshot))
            done = runtime.act(key, "finish", {"result": "成稿"})
            self.assertTrue(done["completed"])
            self.assertEqual(Runtime(runtime.root).read(key)["delivery"], done["delivery"])
            with self.assertRaises(InvalidState):
                runtime.act(key, "record", {"name": "extra", "value": True})

    def test_tools_repair_and_replay(self):
        self.assertEqual([row["name"] for row in list_tools()], ["actrell_start", "actrell_read", "actrell_act"])
        self.assertFalse(call_tool("actrell_trust", {})["accepted"])
        self.assertFalse(call_tool("actrell_act", {"by": "somebody"})["accepted"])
        key = self.runtime.start("edit", {})["instance_id"]
        params = {"instance_id": key, "action": "record", "values": {"name": "标题"}}
        error = call_tool("actrell_act", params, project=self.root)
        self.assertEqual(error["template"]["name"], "标题")
        params.update(values={"name": "标题", "value": "原稿"}, request_id="unique")
        receipt = call_tool("actrell_act", params, project=self.root)
        self.runtime.act(key, "finish", {"result": "ok"})
        replay = self.runtime.act(**params)
        self.assertEqual(receipt["result"], replay["result"])
        self.assertEqual(replay["revision"], 2)
        with self.assertRaises(RequestConflict):
            self.runtime.act(key, "finish", {"result": "x"}, request_id="unique")

    def test_incremental_and_versioned(self):
        r = self.runtime
        key = r.start("edit", {})["instance_id"]
        for index in range(5):
            r.act(key, "record", {"name": str(index), "value": index})
        delta = r.read(key, since=3, limit=2)
        self.assertEqual(delta["changes"]["next_offset"], 2)
        self.assertTrue({"goal", "rules", "records"}.isdisjoint(delta))
        self.assertEqual(list(r.read(key, "events", since=3, offset=2)["detail"]["items"]), ["6"])
        with self.assertRaises(RevisionConflict):
            r.act(key, "record", {"name": "1", "value": 2})
        r.act(key, "record", {"name": "1", "value": 2, "version": 1})
        self.assertEqual(r.read(key, "record/1")["detail"], {"version": 2, "value": 2})
        with self.assertRaises(InvalidRequest):
            r.act(key, "record", {"name": "6", "value": "x" * 1025})
        self.assertEqual(r.read(key)["revision"], 7)

    def test_program_owns_its_operations_and_observation(self):
        (self.source / "references").mkdir()
        guide = self.source / "references/editor.md"
        guide.write_text("审稿说明")
        (self.source / "requirements.txt").write_text("# 标准库")
        (self.source / "architecture.py").write_text('''
def initialize(ctx):
    ctx.state["steps"] = 0
    (ctx.data_dir / "origin").write_text(ctx.mode)

def observe(ctx):
    steps = ctx.state.pop("steps")
    return {"steps": steps, "mode": (ctx.data_dir / "origin").read_text(),
            "actions": {"edit": {}} if not steps else {"revise": {}}}

def act(ctx):
    ctx.state["steps"] += 1
    return {"count": ctx.state["steps"]}

def evaluate(ctx):
    return [] if ctx.state["steps"] else ["尚未编辑"]
''')
        r = self.runtime
        guide_view = r.start("edit")
        self.assertIn("requirements", guide_view)
        r.trust("edit", version=guide_view["version"])
        definition = {"goal": "改稿", "records": False}
        a = r.start("edit", {}, definition=definition, version=guide_view["version"])
        key = a["instance_id"]
        self.assertEqual(a["observation"]["mode"], "live")
        trial = r.start("edit", {}, trial=True)
        self.assertEqual(trial["observation"]["mode"], "trial")
        r.trials(remove=trial["instance_id"])
        guide.write_text("新版")
        self.assertEqual(r.read(key, "references/editor.md")["detail"], "审稿说明")
        self.assertNotEqual(r.start("edit")["version"], guide_view["version"])
        self.assertNotIn("record", a["actions"])
        with self.assertRaises(InvalidRequest):
            r.act(key, "finish", {"result": "x"})
        self.assertIn("revise", r.act(key, "edit")["actions"])
        with self.assertRaises(InvalidRequest):
            r.act(key, "edit")
        self.assertEqual(r.act(key, "revise")["result"]["count"], 2)
        self.assertTrue(r.act(key, "finish", {"result": "ok"})["completed"])

    def test_vote_change_tie_and_invalid_tally(self):
        self.install_fixture("quorum-vote")
        r = self.runtime
        params = {"topic": "选址", "choices": ["东", "西"], "voters": ["甲", "乙"], "quorum": 2}
        key = r.start("quorum-vote", params)["instance_id"]
        with self.assertRaises(InvalidRequest):
            r.act(key, "vote", {"voter": "丙", "choice": "东"})
        for voter, choice in [("甲", "东"), ("乙", "东"), ("甲", "西")]:
            r.act(key, "vote", {"voter": voter, "choice": choice})
        for counts in [{"东": 2}, {"东": True, "西": 1}]:
            with self.assertRaises(InvalidRequest):
                r.act(key, "finish", {"tally": counts})
        self.assertTrue(r.act(key, "finish", {"tally": {"东": 1, "西": 1}})["completed"])

    def test_render_failure_keeps_commit(self):
        key = self.runtime.start("edit", {})["instance_id"]
        with patch("actrell.runtime.session.Session.view", side_effect=ValueError("no view")):
            reply = self.runtime.act(key, "record", {"name": "x", "value": 1})
        self.assertTrue(reply["accepted"])
        self.assertIn("observation_error", reply)
        self.assertEqual(self.runtime.read(key)["records"]["x"]["value"], 1)


class Literature(IsolatedHome):
    def board(self, backend):
        runtime = Runtime(self.home / backend, config={"storage": {"backend": backend}})
        return runtime.open(runtime.start("literature-board", {"topic": "陶器"})["instance_id"])

    def test_independent_graphs_revisions_and_handoff(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            item.act("post", {"id": "N", "question": "年代？"})
            for kind in ("thesis", "paper"):
                for key in ("a", "b"):
                    item.act(kind, {"id": key, "text": "文字" + key})
            for source, target in [("a", "b"), ("b", "a")]:
                item.act("cite", {"source": source, "target": target})
                item.act("relate", {"source": target, "target": source, "relation": "质疑"})
            item.act("link", {"paper": "b", "thesis": "a", "evidence": "材料"})
            item.act("resolve", {"id": "N", "version": 1, "basis": "thesis/a", "answer": "唐"})
            self.assertEqual(len(item.read("thesis/a")["detail"]["arguments"]["items"]), 2)
            self.assertEqual(item.read("paper/b")["detail"]["links"]["items"][0]["thesis"], "a")
            updated = {"id": "b", "text": "更正", "version": 1}
            self.assertTrue(item.act("paper", updated, options=ExecutionOptions(check=True))["check"])
            self.assertEqual(item.read("paper/b")["detail"]["version"], 1)
            receipt = item.act("paper", updated)
            self.assertEqual(receipt["result"]["reopened"], 1)
            with self.assertRaises(InvalidRequest):
                item.act("paper", updated)
            final = {"theses": ["a"], "conclusion": "宋"}
            with self.assertRaises(InvalidRequest):
                item.act("finish", final)
            item = Runtime(self.home / backend).open(item.id)
            item.act("resolve", {"id": "N", "version": 3, "basis": "paper/b", "answer": "宋"})
            self.assertEqual(len(item.read(since=receipt["revision"])["observation"]["edits"]["items"]), 1)
            link = item.read("thesis/a")["detail"]["links"]["items"][0]
            self.assertTrue(link["stale"])
            with self.assertRaises(InvalidRequest):
                item.act("finish", final)
            item.act("link", {"paper": "b", "thesis": "a", "evidence": "更正材料", "version": link["version"]})
            item.act("resolve", {"id": "N", "version": 5, "basis": "paper/b", "answer": "宋"})
            self.assertTrue(item.act("finish", final)["completed"])
            self.assertEqual(item.read()["delivery"], final)
            self.assertNotIn("team", item.storage.read(item.id))
            self.assertTrue((item.directory / "literature.sqlite").is_file())

    def test_interruption_between_the_two_commits(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            target = ("actrell.storage.file.FileTransaction" if backend == "file"
                      else "actrell.storage.sqlite.SQLiteTransaction")
            with patch(target + ".commit", side_effect=OSError("interrupt")), self.assertRaises(OSError):
                item.act("paper", {"id": "a", "text": "文献"})
            item = Runtime(self.home / backend).open(item.id)
            interrupted = item.read()
            self.assertEqual(interrupted["interrupted"], "paper")
            with self.assertRaises(InvalidState):
                item.act("thesis", {"id": "b", "text": "观点"})
            result = item.act("retry")
            self.assertEqual(result["request_id"], interrupted["request_id"])
            self.assertEqual(result["revision"], 2)
            self.assertEqual(len(item.read("edits")["detail"]["items"]), 1)

    def test_same_node_concurrent_updates(self):
        for backend in ("file", "sqlite"):
            item = self.board(backend)
            item.act("paper", {"id": "a", "text": "初稿"})

            def write(index, item=item):
                try:
                    item.act("paper", {"id": "a", "text": str(index), "version": 1})
                    return True
                except InvalidRequest as error:
                    self.assertEqual(error.code, "board.conflict")
                    return False

            with ThreadPoolExecutor(4) as pool:
                self.assertEqual(sum(pool.map(write, range(4))), 1)
            self.assertEqual(item.read("paper/a")["detail"]["version"], 2)

    def test_sqlite_commit_cleanup_preserves_interrupted_successor(self):
        from actrell.storage.sqlite import SQLiteTransaction

        item = self.board("sqlite")
        commit = SQLiteTransaction.commit

        def interleave(tx, key, receipt):
            commit(tx, key, receipt)
            # The next writer acquires the released SQLite lock before cleanup.
            with patch.object(SQLiteTransaction, "commit", side_effect=OSError), self.assertRaises(OSError):
                item.act("thesis", {"id": "B", "text": "观点"})

        with patch.object(SQLiteTransaction, "commit", interleave):
            item.act("paper", {"id": "A", "text": "文献"})
        self.assertEqual(item.read()["interrupted"], "thesis")
        self.assertEqual(item.act("retry")["revision"], 3)
        self.assertEqual(len(item.read("edits")["detail"]["items"]), 2)
