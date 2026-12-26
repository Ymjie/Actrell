"""One long, disrupted run of a complex architecture through the host tools."""

import json
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from . import IsolatedHome
from actrell import Runtime
from actrell.kernel.definition import NAMES, TEXT
from actrell.tools import call_tool

FIXTURE = Path(__file__).parents[1] / "fixtures/water-incident"
REF = {"type": "reference"}
NUMBER = {"type": "number", "minimum": 0}
JUDGED = {"区域": TEXT, "检测": {"type": "array", "items": REF, "minItems": 2, "uniqueItems": True},
          "限值": NUMBER, "中位值": NUMBER}
LIMIT = {"限值": "business/处置标准"}


def role(duties, roster, kinds, **extra):
    return {"duties": duties, "participants": roster, "kinds": kinds, **extra}


DEFINITION = {
    "goal": "查清并消除供水污染，经复测后结案",
    "basis": ["登记和修改标准都须经核验员批准", "同时进行的检测最多两项", "每份研判由核验员独立复核",
              "处置费用合计不得超出预算", "调整后原成员手中的处置工作立即收回", "结案期间不得开展其他工作"],
    "rules": ["标准改变后，按旧标准得出的研判和复测全部重做", "超标区域处置后须重新采样检测", "必做事项不得撤销"],
    "inputs": {"事件": TEXT, "区域": NAMES, "预算": {"type": "integer", "minimum": 0},
               "队伍数": {"type": "integer", "minimum": 1},
               **{name + "名单": NAMES for name in ("指挥长", "采样员", "实验室", "研判员", "处置组", "核验员")}},
    "business": {"处置标准": NUMBER},
    "permissions": {"business": True, "role": True, "obligation": True, "withdraw": False},
    "approvals": {"business": "核验员"},
    "roles": {
        "指挥长": role("登记标准、调整处置组、结案", "指挥长名单", ["结案", "通告"]),
        "采样员": role("分轮采样", "采样员名单", ["采样"]),
        "实验室": role("独立检测", "实验室名单", ["检测"], materials=["采样"]),
        "研判员": role("研判与复测", "研判员名单", ["研判", "复测"], materials=["检测", "研判", "处置"]),
        "处置组": role("消除污染", "处置组名单", ["处置"], materials=["研判"], mutable=["participants"]),
        "核验员": role("独立复核与审批", "核验员名单", ["review", "核查"])},
    "kinds": {
        "采样": {"role": "采样员", "key": "批次", "replace": True,
                 "submission": {"批次": TEXT, "区域": TEXT, "轮次": {"type": "integer", "minimum": 1}, "记录": TEXT}},
        "检测": {"role": "实验室", "key": "检测编号", "replace": True, "bind": {"实验室": "$participant"},
                 "submission": {"检测编号": TEXT, "样本": REF, "实验室": TEXT, "浓度": NUMBER}},
        "研判": {"role": "研判员", "reviewer": "核验员", "review": True, "key": "区域", "replace": True,
                 "bind": LIMIT, "submission": {**JUDGED, "结论": {"enum": ["超标", "达标"]}}},
        "处置": {"role": "处置组", "key": "区域", "replace": True,
                 "submission": {"区域": TEXT, "依据": REF, "费用": {"type": "integer", "minimum": 0}, "记录": TEXT}},
        "复测": {"role": "研判员", "reviewer": "核验员", "review": True, "key": "区域", "replace": True,
                 "bind": LIMIT, "submission": JUDGED},
        "核查": {"role": "核验员", "submission": {"说明": TEXT}},
        "通告": {"role": "指挥长", "submission": {"文件": TEXT}},
        "结案": {"role": "指挥长", "submission": {"处置区域数": {"type": "integer"}, "总费用": {"type": "integer"}}}},
    "limits": {"检测": 2}, "parallel": "队伍数", "ceiling": 4, "revoke_claims": True,
    "completion": {"final": "结案", "exclusive": True, "optional": ["通告"], "references": ["复测"],
                   "covers": [{"kind": kind, "field": "区域", "input": "区域"} for kind in ("研判", "复测")]},
}
INPUTS = {"事件": "余氯异常", "区域": ["东区", "西区", "北区"], "预算": 100, "队伍数": 4, "指挥长名单": ["指挥"],
          "采样员名单": ["采甲", "采乙"], "实验室名单": ["一所", "二所", "三所"], "研判员名单": ["研判"],
          "处置组名单": ["处甲"], "核验员名单": ["核验"]}


class Host:
    """Play the host through call_tool, counting traffic in compact JSON characters."""

    def __init__(self, test, project):
        self.test, self.project = test, project
        self.calls, self.sent, self.received = Counter(), Counter(), Counter()

    def call(self, name, code=None, /, **args):
        if name != "activate" and hasattr(self, "id"):
            args = {"instance_id": self.id, **args}
        reply = call_tool("actrell_" + name, args, project=self.project)
        for counter, value in ((self.sent, args), (self.received, reply)):
            counter[name] += len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
        self.calls[name] += 1
        if code:
            self.test.assertEqual((reply.get("accepted"), reply.get("code")), (False, code), reply)
        else:
            self.test.assertIsNot(reply.get("accepted"), False, reply)
        return reply

    def propose(self, code=None, **proposal):
        return self.call("propose", code, proposal=proposal)

    def claim(self, work, by, code=None):
        self.call("advance")
        reply = self.call("claim", code, work_id=work, by=by)
        return None if code else reply["works"][0]["claim"]

    def start(self, kind, by, **extra):
        return self.claim(self.propose(kind=kind, objective=kind, **extra)["work_id"], by)

    def submit(self, claim, code=None, **values):
        return self.call("submit", code, claim=claim, values=values)

    def refuse(self, claim, message, **values):
        reply = self.submit(claim, "constraint.rejected", **values)
        self.test.assertIn(message, reply["message"])

    def drop(self, claim):
        self.call("submit", claim=claim, control="cancel")

    def decide(self, work, approved=True):
        return self.submit(self.claim(work, "核验"), approved=approved, reason="已核对")

    def standard(self, value, version=None):
        data = {"name": "处置标准", "value": value, "by": "指挥", **({"version": version} if version else {})}
        self.decide(self.propose(business=data)["pending"]["work_id"])

    def sample(self, zone, turn):
        reply = self.submit(self.start("采样", "采甲"), 批次=f"{zone}/{turn}", 区域=zone, 轮次=turn, 记录="artifacts/s.md")
        return reply["result"]["result_id"]

    def assays(self, zone, turn, sample, **values):
        return [self.submit(self.start("检测", lab, materials=[sample]), 检测编号=f"{zone}/{turn}/{lab}",
                            样本=sample, 浓度=value)["result"]["result_id"] for lab, value in values.items()]

    def judge(self, kind, zone, refs, middle, approved=True, **extra):
        reply = self.submit(self.start(kind, "研判", materials=refs), 区域=zone, 检测=refs, 中位值=middle, **extra)
        self.decide(reply["review_work_id"], approved)
        return reply["result"]["result_id"]


class WaterIncident(IsolatedHome):
    def host(self, backend, **inputs):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config = Path(tmp.name, ".actrell/config.json")
        config.parent.mkdir()
        config.write_text(json.dumps({"storage": {"backend": backend}}))
        if not (self.library / "water-incident").exists():
            shutil.copytree(FIXTURE, self.library / "water-incident", ignore=shutil.ignore_patterns("__pycache__"))
        runtime = Runtime(tmp.name)
        version = runtime.architectures("water-incident")["version"]
        runtime.trust("water-incident", version=version)
        host = Host(self, tmp.name)
        self.args = dict(name="water-incident", inputs={**INPUTS, **inputs}, definition=DEFINITION, version=version)
        return host

    def test_activation_guards(self):
        host = self.host("file", 研判员名单=["核验"])
        host.call("activate", "constraint.rejected", **self.args)
        host = self.host("file", 实验室名单=["一所"])
        host.call("activate", "constraint.rejected", **self.args)
        host = self.host("file", 区域=["东区", "东区"])
        host.call("activate", "constraint.rejected", **self.args)
        host = self.host("file", 队伍数=5)
        host.call("activate", "request.invalid", **self.args)

    def test_disrupted_incident(self):
        for backend in ("file", "sqlite"):
            with self.subTest(backend):
                self.run_incident(self.host(backend))

    def run_incident(self, host):
        host.id = host.call("activate", **self.args)["instance_id"]
        host.propose("constraint.rejected", business={"name": "处置标准", "value": 10, "by": "采甲"})
        host.standard(10)

        token = host.start("采样", "采甲")
        host.refuse(token, "不在受影响区域", 批次="南区/1", 区域="南区", 轮次=1, 记录="x")
        host.refuse(token, "格式为", 批次="东区/2", 区域="东区", 轮次=1, 记录="x")
        host.drop(token)

        # Laboratory capacity is two, below the four teams available.
        sample = {zone: host.sample(zone, 1) for zone in INPUTS["区域"]}
        works = [host.propose(kind="检测", objective="检测", materials=[sample["东区"]])["work_id"] for _ in range(3)]
        first, second = host.claim(works[0], "一所"), host.claim(works[1], "二所")
        host.claim(works[2], "三所", "claim.unavailable")
        host.submit(first, "constraint.rejected", 检测编号="东区/1/二所", 样本=sample["东区"], 浓度=30)
        east = [host.submit(token, 检测编号=f"东区/1/{lab}", 样本=sample["东区"], 浓度=value)["result"]["result_id"]
                for token, lab, value in ((first, "一所", 30), (second, "二所", 20))]

        # Two laboratories disagree, so the judgement needs the third.
        token = host.start("研判", "研判", materials=east)
        host.refuse(token, "第三家", 区域="东区", 检测=east, 中位值=25, 结论="超标")
        host.drop(token)
        east.append(host.submit(host.claim(works[2], "三所"), 检测编号="东区/1/三所", 样本=sample["东区"],
                                浓度=28)["result"]["result_id"])
        token = host.start("研判", "研判", materials=east)
        host.refuse(token, "检测区域不符", 区域="西区", 检测=east, 中位值=28, 结论="超标")
        host.refuse(token, "应为 28", 区域="东区", 检测=east, 中位值=30, 结论="超标")
        host.refuse(token, "应为 超标", 区域="东区", 检测=east, 中位值=28, 结论="达标")
        host.drop(token)
        host.judge("研判", "东区", east, 28, approved=False, 结论="超标")
        host.propose("work.blocked", kind="结案", objective="过早结案")
        judged = {"东区": host.judge("研判", "东区", east, 28, 结论="超标")}

        # Resampling the west replaces the sample and drops everything built on it.
        west = host.assays("西区", 1, sample["西区"], 一所=5, 二所=5)
        old = host.judge("研判", "西区", west, 5, 结论="达标")
        sample["西区"] = host.sample("西区", 1)
        current = host.call("context", ref="state")["detail"]["current"]
        self.assertNotIn(old, current["研判"].values())
        self.assertTrue(set(west).isdisjoint(current["检测"].values()))
        west = host.assays("西区", 1, sample["西区"], 一所=20, 二所=20)
        judged["西区"] = host.judge("研判", "西区", west, 20, 结论="超标")
        north = host.assays("北区", 1, sample["北区"], 一所=9, 二所=9)
        token = host.start("复测", "研判", materials=north)
        host.refuse(token, "尚无有效研判", 区域="北区", 检测=north, 中位值=9)
        host.refuse(token, "同一批次", 区域="北区", 检测=[north[0], west[0]], 中位值=14.5)
        host.refuse(token, "须引用检测成果", 区域="北区", 检测=[judged["东区"], north[0]], 中位值=9)
        host.drop(token)
        judged["北区"] = host.judge("研判", "北区", north, 9, 结论="达标")

        # Changing the crew revokes the claim in progress.
        token = host.start("处置", "处甲", materials=[judged["东区"]])
        crew = {"name": "处置组", "participants": ["处乙"], "version": 1}
        host.propose("constraint.rejected", role={**crew, "by": "研判"})
        host.propose("constraint.rejected", role={**crew, "participants": ["一所"], "by": "指挥"})
        host.propose(role={**crew, "by": "指挥"})
        host.submit(token, "claim.expired", 区域="东区", 依据=judged["东区"], 费用=1, 记录="x")
        for zone, cost in (("东区", 60), ("西区", 40)):
            token = host.start("处置", "处乙", materials=[judged[zone]])
            for other in ("西区" if zone == "东区" else "东区", "北区"):
                host.refuse(token, "本区域的超标研判", 区域=zone if other != "北区" else other,
                            依据=judged[other], 费用=1, 记录="x")
            host.refuse(token, "剩余预算", 区域=zone, 依据=judged[zone], 费用=cost + 41, 记录="artifacts/r.md")
            host.submit(token, 区域=zone, 依据=judged[zone], 费用=cost, 记录="artifacts/r.md")

        token = host.start("复测", "研判", materials=east)
        host.refuse(token, "浓度仍超标", 区域="东区", 检测=east, 中位值=28)
        host.drop(token)
        cleared = {}
        for zone in ("东区", "西区"):
            refs = cleared[zone] = host.assays(zone, 2, host.sample(zone, 2), 一所=4, 二所=4)
            host.judge("复测", zone, refs, 4)
        host.judge("复测", "北区", north, 9)

        # A stricter standard reopens the north, whose judgement no longer holds.
        host.standard(8, version=1)
        gaps = host.call("context", ref="gaps")["detail"]
        self.assertEqual(sum(gap["code"] == "gap.business_rule" for gap in gaps), 6)
        refs = {}
        for zone, old_refs, middle, verdict in (("东区", east, 28, "超标"), ("西区", west, 20, "超标"), ("北区", north, 9, "超标")):
            refs[zone] = host.judge("研判", zone, old_refs, middle, 结论=verdict)
        gaps = host.call("context", ref="gaps")["detail"]
        self.assertEqual(sum("尚无有效处置" in gap["message"] for gap in gaps), 3)
        host.propose(obligation={"name": "居民投诉", "reason": "管网末端异味", "review": True, "by": "指挥"})
        for zone, cost in (("东区", 50), ("西区", 30), ("北区", 20)):
            token = host.start("处置", "处乙", materials=[refs[zone]])
            host.submit(token, 区域=zone, 依据=refs[zone], 费用=cost, 记录="artifacts/r.md")
            if zone in cleared:
                # Clean samples taken before the latest treatment prove nothing about it.
                token = host.start("复测", "研判", materials=cleared[zone])
                host.refuse(token, "处置之后", 区域=zone, 检测=cleared[zone], 中位值=4)
                host.drop(token)
            tests = host.assays(zone, 3, host.sample(zone, 3), 一所=3, 二所=3)
            host.judge("复测", zone, tests, 3)

        # The notice stays unfinished without blocking closure. The complaint does not.
        host.start("通告", "指挥")
        closing = host.start("结案", "指挥")
        host.propose("work.blocked", kind="采样", objective="独占期间")
        final = [row for row in host.call("context", ref="state")["detail"]["current"]["复测"].values()]
        host.refuse(closing, "应为 100", 复测=final, 处置区域数=3, 总费用=99)
        host.refuse(closing, "应为 3", 复测=final, 处置区域数=2, 总费用=100)
        host.refuse(closing, "全部有效复测", 复测=final[:2], 处置区域数=3, 总费用=100)
        host.submit(closing, 复测=final, 处置区域数=3, 总费用=100)
        self.assertFalse(host.call("advance")["completed"])
        host.propose("request.permission", obligation={"name": "居民投诉", "action": "withdraw", "reason": "忽略",
                                                       "basis": final[:1], "version": 1, "by": "指挥"})
        pending = host.propose(obligation={"name": "居民投诉", "action": "satisfy", "reason": "复测达标",
                                           "results": final, "version": 1, "by": "指挥"})["pending"]
        host.decide(pending["work_id"])
        host.submit(host.start("结案", "指挥"), 复测=final, 处置区域数=3, 总费用=100)
        self.assertTrue(host.call("advance", check=True)["would_complete"])
        sealed = host.call("advance")
        self.assertTrue(sealed["completed"])
        host.propose("instance.sealed", kind="采样", objective="封存后")
