"""Exercise the public runtime without any team or task abstractions."""

from unittest.mock import patch

from actrell import (
    InvalidRequest,
    InvalidState,
    RequestConflict,
    RevisionConflict,
    Runtime,
)
from actrell.tools import call_tool, list_tools

from . import IsolatedHome, review_fixture


class Missions(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.source = self.library / "edit"
        self.source.mkdir(parents=True)
        (self.source / "ARCHITECTURE.md").write_text("修改稿件并说明理由")
        self.root = self.home / "project"
        self.runtime = Runtime(self.root)
        key = review_fixture(self.runtime, "edit", {"goal": "修改稿件并说明理由"})
        self.runtime.definitions("edit", select=key)

    def test_user_architecture_is_self_contained(self):
        with patch("actrell.catalog.libraries.BUILTIN", self.home / "empty"):
            for backend in ("file", "sqlite"):
                runtime = Runtime(self.root / backend, config={"architecture": "user/edit",
                                                               "storage": {"backend": backend}})
                self.assertEqual(runtime.start(), {"inputs": {}, "open": True})
                view = runtime.start(inputs={"稿件": "博物馆展签"})
                self.assertEqual(runtime.read()["instances"][0]["summary"], "博物馆展签")
                self.assertEqual(set(view["actions"]), {"record", "finish"})
                delivery = {"result": {"标题": "夜游"}}
                done = runtime.act(view["view_id"], "finish", delivery)
                self.assertEqual(done["delivery"], delivery)

    def test_zero_work_and_zero_records(self):
        preview = self.runtime.start("edit", {}, check=True)
        self.assertTrue(preview["check"])
        self.assertNotIn("instance_id", preview)
        self.assertEqual(self.runtime.instances(), [])
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.root / backend, config={"storage": {"backend": backend}})
            key = runtime.start("edit", {"稿件": "草稿"})["instance_id"]
            view = runtime.read(key)
            self.assertEqual(runtime.read()["instances"], [{"instance_id": key, "revision": 1,
                                                            "summary": "草稿", "completed": False}])
            self.assertEqual(set(view["actions"]), {"record", "finish"})
            snapshot = runtime._storage.read(key)
            self.assertTrue({"roles", "works", "delivery", "team", "results"}.isdisjoint(snapshot))
            done = runtime.act(runtime.read(key)["view_id"], "finish", {"result": "成稿"})
            self.assertTrue(done["completed"])
            self.assertTrue(runtime.read()["instances"][0]["completed"])
            self.assertEqual(Runtime(runtime.root).read(key)["delivery"], done["delivery"])
            with self.assertRaises(InvalidState):
                runtime.act(view["view_id"], "record", {"name": "extra", "value": True})

    def test_tools_repair_and_replay(self):
        self.assertEqual([row["name"] for row in list_tools()], ["actrell_start", "actrell_read", "actrell_act"])
        self.assertFalse(call_tool("actrell_trust", {})["accepted"])
        self.assertFalse(call_tool("actrell_act", {"by": "somebody"})["accepted"])
        key = self.runtime.start("edit", {})["instance_id"]
        params = {"view_id": self.runtime.read(key)["view_id"], "action": "record", "values": {"name": "标题"}}
        error = call_tool("actrell_act", params, project=self.root)
        self.assertEqual(error["values"]["name"], "标题")
        params.update(values={"name": "标题", "value": "原稿"})
        receipt = call_tool("actrell_act", params, project=self.root)
        self.runtime.act(self.runtime.read(key)["view_id"], "finish", {"result": "ok"})
        replay = self.runtime.act(**params)
        self.assertEqual(receipt["result"], replay["result"])
        self.assertEqual(replay["revision"], 2)
        with self.assertRaises(RequestConflict):
            self.runtime.act(params["view_id"], "finish", {"result": "x"})

    def test_incremental_and_versioned(self):
        r = self.runtime
        key = r.start("edit", {})["instance_id"]
        for index in range(5):
            r.act(r.read(key)["view_id"], "record", {"name": str(index), "value": index})
        delta = r.read(key, since=3, limit=2)
        self.assertEqual(delta["changes"]["next_offset"], 2)
        self.assertTrue({"goal", "rules", "records"}.isdisjoint(delta))
        self.assertEqual(list(r.read(key, "events", since=3, offset=2)["detail"]["items"]), ["6"])
        with self.assertRaises(RevisionConflict):
            r.act(r.read(key)["view_id"], "record", {"name": "1", "value": 2})
        r.act(r.read(key)["view_id"], "record", {"name": "1", "value": 2, "version": 1})
        self.assertEqual(r.read(key, "record/1")["detail"], {"version": 2, "value": 2})
        with self.assertRaises(InvalidRequest):
            r.act(r.read(key)["view_id"], "record", {"name": "6", "value": "x" * 1025})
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
        selected = review_fixture(r, "edit", definition)
        r.definitions("edit", select=selected)
        a = r.start("edit", {}, version=guide_view["version"])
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
            r.act(r.read(key)["view_id"], "finish", {"result": "x"})
        self.assertIn("revise", r.act(r.read(key)["view_id"], "edit")["actions"])
        with self.assertRaises(InvalidRequest):
            r.act(r.read(key)["view_id"], "edit")
        self.assertEqual(r.act(r.read(key)["view_id"], "revise")["result"]["count"], 2)
        self.assertTrue(r.act(r.read(key)["view_id"], "finish", {"result": "ok"})["completed"])

    def test_vote_change_tie_and_invalid_tally(self):
        self.install_fixture("quorum-vote")
        r = self.runtime
        params = {"topic": "选址", "choices": ["东", "西"], "voters": ["甲", "乙"], "quorum": 2}
        bound = Runtime(self.root, config={"architecture": "user/quorum-vote"})
        self.assertEqual(set(bound.start()["inputs"]), set(params))
        created = bound.start(inputs=params)
        self.assertEqual(created["actions"]["vote"]["fields"]["choice"], "enum(" + "|".join(params["choices"]) + ")")
        key = created["instance_id"]
        with self.assertRaises(InvalidRequest):
            r.act(r.read(key)["view_id"], "vote", {"voter": "丙", "choice": "东"})
        for voter, choice in [("甲", "东"), ("乙", "东"), ("甲", "西")]:
            r.act(r.read(key)["view_id"], "vote", {"voter": voter, "choice": choice})
        for counts in [{"东": 2}, {"东": True, "西": 1}]:
            with self.assertRaises(InvalidRequest):
                r.act(r.read(key)["view_id"], "finish", {"tally": counts})
        self.assertTrue(r.act(r.read(key)["view_id"], "finish", {"tally": {"东": 1, "西": 1}})["completed"])

    def test_render_failure_keeps_commit(self):
        key = self.runtime.start("edit", {})["instance_id"]
        observed = self.runtime.read(key)["view_id"]
        with patch("actrell.runtime.session.Session.view", side_effect=ValueError("no view")):
            reply = self.runtime.act(observed, "record", {"name": "x", "value": 1})
        self.assertTrue(reply["accepted"])
        self.assertIn("observation_error", reply)
        self.assertEqual(self.runtime.read(key)["records"]["x"]["value"], 1)
