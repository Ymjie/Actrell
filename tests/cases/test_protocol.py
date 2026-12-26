from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from . import IsolatedHome
from actrell import (ConstraintViolation, ExecutionOptions, InvalidRequest, InvalidState,
                     RequestConflict, RevisionConflict, Runtime)
from actrell.kernel.definition import TEXT, NAMES
from .test_catalog import BASIC

VOTE = {
    "goal": "投票", "basis": ["达到最低人数后由主持人核对精确票数并封票"], "rules": ["封票前允许改票"],
    "inputs": {"topic": TEXT, "choices": NAMES, "voters": NAMES, "quorum": {"type": "integer"}},
    "roles": {"投票人": {"duties": "选择", "participants": "voters", "kinds": ["vote"]},
              "主持人": {"duties": "统计", "kinds": ["close"]}},
    "kinds": {"vote": {"role": "投票人", "key": "$participant", "replace": True, "submission": {"choice": TEXT}},
              "close": {"role": "主持人", "submission": {"tally": {"type": "object"}}}},
    "completion": {"final": "close", "requires": ["vote"], "covers": [], "references": []},
}
POLL = {"topic": "time", "voters": ["A", "B"], "choices": ["am", "pm"], "quorum": 2}


def start(runtime, name, definition, inputs=None, **options):
    return runtime.activate(name, inputs, version=runtime.architectures(name)["version"],
                            definition=definition, **options)


def assign(instance, kind, by="host", **extra):
    work = instance.propose({"kind": kind, "objective": kind, **extra})
    instance.advance()
    return instance.claim(work_id=work["work_id"], by=by)["works"][0]["claim"]


class Protocol(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runtime = Runtime(self.root)
        self.folder = self.library / "sample"
        self.folder.mkdir(parents=True)
        (self.folder / "ARCHITECTURE.md").write_text("交付")

    def test_vote(self):
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.root / backend, config={"storage": {"backend": backend}})
            with self.assertRaises(ConstraintViolation):
                start(runtime, "quorum-vote", VOTE, {**POLL, "quorum": 3})
            instance = runtime.activate("quorum-vote", POLL)
            token = assign(instance, "vote", "A")
            for check in (True, False):
                with self.assertRaises(ConstraintViolation) as caught:
                    instance.submit(token, {"choice": "bad"}, options=ExecutionOptions(check=check))
                self.assertEqual(caught.exception.field, "choice")
            instance.submit(token, {"choice": "am"})
            with self.assertRaises(ConstraintViolation):
                assign(instance, "close")
            instance.submit(assign(instance, "vote", "A"), {"choice": "pm"})
            self.assertEqual(instance.context("R2")["detail"]["replaces"], "R1")
            self.assertIn("还需 1 名投票人", [g["message"] for g in instance.advance()["gaps"]])
            instance.submit(assign(instance, "vote", "B"), {"choice": "pm"})
            token = assign(instance, "close")
            with self.assertRaises(ConstraintViolation):
                instance.submit(token, {"tally": {"pm": 2}})
            params = {"tally": {"am": 0, "pm": 2}}
            once = ExecutionOptions(request_id="close")
            instance.submit(token, params, options=once)
            self.assertFalse(instance.context()["sealed"])
            preview = instance.advance(options=ExecutionOptions(check=True))
            self.assertTrue(preview["would_complete"])
            self.assertNotIn("completed", preview)
            self.assertFalse(instance.context()["sealed"])
            reopened = Runtime(runtime.root).open(instance.id)
            self.assertTrue(reopened.advance()["completed"])
            self.assertTrue(reopened.submit(token, params, options=once)["reused"])
            with self.assertRaises(RequestConflict):
                reopened.submit(token, {"tally": {}}, options=once)
            with self.assertRaises(InvalidState):
                reopened.memory(content="late")

    def test_snapshot_memory_and_rollback(self):
        folder = self.folder
        instance = start(self.runtime, "sample", BASIC)
        (folder / "constraints.py").write_text('''
from actrell import ConstraintViolation

def validate_claim(ctx):
    if ctx.participant == "no":
        raise ConstraintViolation("participant", "换人")

def validate_state(ctx):
    assert not hasattr(ctx, "memories")
    if ctx.proposed_state.final:
        assert not ctx.state.final or ctx.state == ctx.proposed_state
        if ctx.results[ctx.proposed_state.final]["values"]["value"] < 1:
            ctx.proposed_state.current["bad"] = 1

def check_completion(ctx):
    return [] if ctx.state.final else ["缺交付"]
''')
        self.runtime.trust("sample", version=self.runtime.architectures("sample")["version"])
        upgraded = start(self.runtime, "sample", BASIC)
        (folder / "ARCHITECTURE.md").write_text("新版")
        (folder / "constraints.py").unlink()
        self.assertEqual(self.runtime.open(instance.id).context("original")["detail"], "交付")
        instance.submit(assign(instance, "finish", "no"), {})
        self.assertTrue(instance.advance()["completed"])
        before = upgraded.context()
        m = upgraded.memory(content="已完成")
        upgraded.memory(m["memory_id"], version=1, content="")
        with self.assertRaises(RevisionConflict):
            upgraded.memory(m["memory_id"], version=1, content="stale")
        self.assertEqual(upgraded.context(), before)
        reopened = Runtime(self.root).open(upgraded.id)
        self.assertEqual(reopened.memory(m["memory_id"])["version"], 2)
        with self.assertRaises(ConstraintViolation):
            assign(reopened, "finish", "no", submission={"value": {"type": "integer"}})
        claim = reopened.claim()["works"][0]["claim"]
        before = reopened.context()
        with self.assertRaisesRegex(InvalidState, "validate_state"):
            reopened.submit(claim, {"value": 0})
        self.assertEqual(before, reopened.context())
        reopened.submit(claim, {"value": 1})
        self.assertTrue(reopened.advance()["completed"])

    def test_concurrent_claim_submit_controls(self):
        for backend in ("file", "sqlite"):
            runtime = Runtime(self.root, config={"storage": {"backend": backend, "path": backend}})
            instance = start(runtime, "sample", BASIC)
            instance.propose({"kind": "finish", "objective": "ok"})
            instance.advance()
            with ThreadPoolExecutor(5) as pool:
                claims = list(pool.map(lambda _: instance.claim()["works"], range(5)))
                self.assertEqual(sum(map(len, claims)), 1)
                token = next(batch[0]["claim"] for batch in claims if batch)
                instance.submit(token, control="block", reason="delay")
                with self.assertRaises(InvalidRequest):
                    instance.submit(token, {})
                instance.submit(token, control="resume")
                instance.submit(token, control="release")
                with self.assertRaises(InvalidState):
                    instance.submit(token, {})
                token = instance.claim()["works"][0]["claim"]
                once = ExecutionOptions(request_id="only")
                results = list(pool.map(lambda _: instance.submit(token, {}, options=once), range(5)))
                self.assertEqual(sum(r["reused"] for r in results), 4)
            self.assertTrue(instance.advance()["completed"])

    def test_replacement_during_review_and_bindings(self):
        kinds = {"finish": {}, "record": {
            "submission": {"key": TEXT, "topic": TEXT, "assignee": TEXT, "id": TEXT},
            "bind": {"topic": "subject", "id": "$work", "assignee": "$participant"},
            "key": "key", "replace": True}}
        definition = {**BASIC, "inputs": {"subject": TEXT}, "kinds": kinds}
        instance = start(self.runtime, "sample", definition, {"subject": "pricing"})
        pending = assign(instance, "record", "A", review=True)
        instance.submit(pending, {"key": "same"})
        instance.advance()
        reviewer = instance.claim(by="B")["works"][0]["claim"]
        second = instance.submit(assign(instance, "record", "C"), {"key": "same"})
        self.assertEqual(second["result"]["values"], {"key": "same", "topic": "pricing", "id": "W3", "assignee": "C"})
        with self.assertRaisesRegex(InvalidRequest, "changed during review"):
            instance.submit(reviewer, {"approved": True, "reason": "ok"})
        instance.submit(reviewer, {"approved": False, "reason": "expired"})
        dependent = assign(instance, "publish", materials=["R2"])
        instance.submit(assign(instance, "record"), {"key": "same"})
        with self.assertRaisesRegex(InvalidRequest, "stale"):
            instance.submit(dependent, {})
        instance.submit(dependent, control="cancel")
        summary = instance.context()
        self.assertNotIn("delivery", summary.get("forms", {}))
        current = {row["result_id"]: row["current"] for row in summary["recent"]}
        self.assertFalse(current["R2"])
        self.assertTrue(current["R4"])
        self.assertEqual(instance.context("state")["detail"]["current"]["record"], {"same": "R4"})

    def test_activation_definition_role_and_advance_guards(self):
        (self.folder / "constraints.py").write_text("""
from actrell import ConstraintViolation

def validate_definition(ctx):
    if not ctx.definition.dynamic_roles:
        raise ConstraintViolation("dynamic_roles", "required")

def validate_role(ctx):
    if not ctx.role.get("participants"):
        raise ConstraintViolation("participants", "specify members")

def validate_advance(ctx):
    if not ctx.roles:
        raise ConstraintViolation("roles", "need one role")
""")
        self.runtime.trust("sample", version=self.runtime.architectures("sample")["version"])
        with self.assertRaises(ConstraintViolation):
            start(self.runtime, "sample", BASIC)
        instance = start(self.runtime, "sample", {**BASIC, "dynamic_roles": True})
        instance.propose({"kind": "finish", "objective": "test"})
        with self.assertRaises(ConstraintViolation):
            instance.advance()
        self.assertEqual(instance.context()["progress"]["queued"], 1)
        role = {"name": "writer", "duties": "write"}
        with self.assertRaises(ConstraintViolation):
            instance.propose({"role": role})
        self.assertEqual(instance.context()["roles"], {})
        instance.propose({"role": {**role, "participants": ["A"]}})
        self.assertEqual(instance.advance()["progress"]["ready"], 1)

    def test_incompatible_binding_cannot_poison_cache(self):
        for spec in ({"type": "string"}, {"type": "array", "minItems": 3}):
            kind = {"submission": {"answer": spec}, "bind": {"answer": "options"}}
            definition = {**BASIC, "inputs": {"options": NAMES}, "kinds": {"finish": kind},
                          "completion": {"final": "finish", "covers": []}}
            for check in (True, False):
                with self.assertRaises(InvalidRequest) as caught:
                    start(self.runtime, "sample", definition, {"options": ["A", "B"]}, check=check)
                self.assertEqual(caught.exception.field, "kinds.finish.bind.answer")
                self.assertIsNone(self.runtime.architectures("sample")["definition_id"])
        self.assertEqual(self.runtime.instances(), [])

    def test_vote_rejects_incompatible_tally_before_registration(self):
        candidate = deepcopy(VOTE)
        candidate["kinds"]["close"]["submission"]["tally"] = {"type": "array"}
        with self.assertRaises(ConstraintViolation) as caught:
            start(self.runtime, "quorum-vote", candidate, POLL)
        self.assertEqual(caught.exception.field, "kinds.close.submission.tally")
        self.assertEqual(self.runtime.architectures("quorum-vote")["definition_source"], "package")
        self.assertFalse(self.runtime.definitions("quorum-vote")["history"])
