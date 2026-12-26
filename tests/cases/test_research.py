from copy import deepcopy
import shutil
from tempfile import TemporaryDirectory

from . import IsolatedHome
from actrell import ConstraintViolation, InvalidRequest, Runtime
from actrell.kernel.definition import NAMES, TEXT
from .test_protocol import assign, start

EVIDENCE = {"type": "array", "minItems": 1, "items": {
    "type": "object", "fields": {"source": TEXT, "content": TEXT}}}
RESEARCH = {
    "goal": "交付简报", "basis": ["必答问题须逐题回答并提供证据"], "rules": ["处理异议后再综合"],
    "inputs": {"topic": TEXT, "questions": {**NAMES, "default": []},
               "workers": {"type": "integer", "minimum": 1, "default": 5}},
    "parallel": "workers", "open": True, "dynamic_roles": True,
    "roles": {name: {"duties": name} for name in ("主控者", "调研员", "核验员", "撰稿人")},
    "kinds": {
        "research": {"role": "调研员", "reviewer": "核验员", "submission": {
            "question": TEXT, "answer": TEXT, "evidence": EVIDENCE}},
        "brief": {"role": "撰稿人", "submission": {"report": TEXT, "rationale": TEXT, "citations": {
            "type": "array", "items": {"type": "reference"}, "minItems": 1}}}},
    "completion": {"final": "brief", "requires": ["research"], "references": ["citations"], "covers": [
        {"kind": "research", "field": "question", "input": "questions"}]},
}


def answer(question):
    return {"question": question, "answer": "1", "evidence": [{"source": "台账", "content": "共 1 项"}]}


class Research(IsolatedHome):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.runtime = Runtime(tmp.name)

    def test_rolling(self):
        questions = [f"Q{i}" for i in range(10)]
        item = self.runtime.activate("research-brief", {"topic": "统计", "questions": questions})
        for q in questions:
            item.propose({"kind": "research", "objective": q})
        item.advance()
        pending = []
        for batch, complete in [(5, 3), (3, 5), (2, 2)]:
            claimed = item.claim(by="team")["works"]
            self.assertEqual(len(claimed), batch)
            pending.extend(claimed)
            self.assertEqual(item.claim()["works"], [])
            for work in pending[:complete]:
                item.submit(work["claim"], answer(work["objective"]))
            pending = pending[complete:]
            self.assertFalse(item.advance()["completed"])
        self.finish(item)

    def finish(self, item):
        token = assign(item, "brief")
        with self.assertRaises(InvalidRequest):
            item.submit(token, {"report": "完成", "citations": ["R99"], "rationale": "已覆盖"})
        item.submit(token, {"report": "完成", "citations": ["R1"], "rationale": "已覆盖"})
        self.assertTrue(item.advance()["completed"])

    def test_open_research_and_review(self):
        item = start(self.runtime, "research-brief", RESEARCH, {"topic": "账目"})
        with self.assertRaises(InvalidRequest):
            assign(item, "research", submission={"answer": {"required": False}})
        token = assign(item, "research", review=True)
        item.submit(token, answer("有几项"))
        self.assertEqual(item.advance()["decisions"], ["W2"])
        with self.assertRaises(InvalidRequest):
            item.claim(work_id="W2")
        review = item.claim(by="审核")["works"][0]
        self.assertEqual(review["role"], "核验员")
        item.submit(review["claim"], {"approved": True, "reason": "台账一致"})
        item.propose({"role": {"name": "核算员", "duties": "核算", "kinds": ["convert"],
                               "materials": ["research"], "participants": ["A"]}})
        fields = {"annual_data": {"type": "array", "items": {"type": "object", "fields": {
            "year": {"type": "integer"}, "amount": {"type": "number"}}}}, "source": {"type": "reference"}}
        token = assign(item, "convert", "A", submission=fields, materials=["R1"], role="核算员")
        data = {"annual_data": [{"year": 2025, "amount": 1}], "source": "R2"}
        with self.assertRaises(InvalidRequest):
            item.submit(token, data)
        item.submit(token, {**data, "source": "R1"})
        self.finish(item)

    def test_progressive_constraints(self):
        folder = self.library / "report"
        folder.mkdir(parents=True)
        shutil.copy(self.runtime.catalog.resolve("research-brief").directory / "ARCHITECTURE.md", folder)
        old = start(self.runtime, "report", RESEARCH, {"topic": "材料"})
        (folder / "constraints.py").write_text('''
from actrell import ConstraintViolation

def validate_submission(ctx):
    if ctx.work.kind == "research":
        evidence = ctx.submission["evidence"]
        if len({e.source.strip() for e in evidence}) < 2:
            raise ConstraintViolation(field="evidence", message="需要两个来源")
        for i, item in enumerate(evidence):
            if not item.content.strip():
                raise ConstraintViolation(f"evidence[{i}].content", "请补充内容")
''')
        self.runtime.trust("report", version=self.runtime.architectures("report")["version"])
        new = start(self.runtime, "report", RESEARCH, {"topic": "材料", "questions": ["Q"]})
        old = self.runtime.open(old.id)
        old.submit(assign(old, "research"), answer("Q"))
        token = assign(new, "research")
        data = answer("other")
        with self.assertRaises(ConstraintViolation):
            new.submit(token, data)
        data["evidence"].append({"source": "纪要", "content": " "})
        with self.assertRaises(ConstraintViolation) as caught:
            new.submit(token, data)
        self.assertEqual(caught.exception.field, "evidence[1].content")
        repair = caught.exception.feedback["template"]
        self.assertEqual(repair["evidence"][0], data["evidence"][0])
        self.assertEqual(repair["evidence"][1], {"source": "纪要", "content": "<string>"})
        data = repair
        data["evidence"][1]["content"] = "确认"
        new.submit(token, data)
        with self.assertRaises(InvalidRequest) as blocked:
            assign(new, "brief")
        self.assertEqual(blocked.exception.violation["parameters"]["gaps"][0]["parameters"]["value"], "Q")
        new.submit(assign(new, "research"), {**data, "question": "Q"})
        self.finish(new)

    def test_kernel_checks_extraction_before_reuse(self):
        extracted = deepcopy(RESEARCH)
        simple = deepcopy(extracted)
        simple["completion"] = {"final": "brief", "requires": ["research"]}
        preview = start(self.runtime, "research-brief", simple, {"topic": "open"}, check=True)
        self.assertFalse(preview["completion"].get("covers"))
        fields = extracted["kinds"]["brief"]["submission"]
        fields["citations"] = {"type": "string"}
        with self.assertRaises(InvalidRequest) as caught:
            start(self.runtime, "research-brief", extracted, {"topic": "open"})
        self.assertEqual(caught.exception.field, "kinds.brief.submission.citations")
        del fields["citations"]
        preview = start(self.runtime, "research-brief", extracted, {"topic": "open"}, check=True)
        self.assertNotIn("definition", preview)
        self.assertTrue(preview["accepted"])
        verified = self.runtime.compile("research-brief", definition=extracted, check=True,
                                        version=self.runtime.architectures("research-brief")["version"])
        self.assertEqual(verified["definition_id"], preview["definition_id"])
        citation = verified["definition"]["kinds"]["brief"]["submission"]["citations"]
        self.assertEqual(citation["items"], {"type": "reference"})
        self.assertEqual(self.runtime.architectures("research-brief")["definition_source"], "package")
        self.assertFalse(self.runtime.definitions("research-brief")["history"])
        start(self.runtime, "research-brief", extracted, {"topic": "open"})
        item = self.runtime.activate("research-brief", {"topic": "reuse", "questions": ["Q1"]})
        item.submit(assign(item, "research"), answer("Q2"))
        with self.assertRaises(InvalidRequest) as blocked:
            assign(item, "brief")
        self.assertEqual(blocked.exception.code, "work.blocked")
        item.submit(assign(item, "research"), answer("Q1"))
        self.finish(item)
