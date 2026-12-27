"""A shared board with independently editable facts and reasoning."""

import json
from contextlib import closing

from . import planner
from .queries import detail, materials, summary
from .business import act as act
from .store import connect
from .store import initialize as initialize

TEXT = {"type": "string"}
VERSION = {"type": "integer", "minimum": 1}
UPDATE = {**VERSION, "required": False}
TASK = {**TEXT, "required": False, "description": "所属问题，默认为主问题"}
ENTRY = {"id": TEXT, "text": TEXT, "version": UPDATE, "task": TASK}
PAIR = {"source": TEXT, "target": TEXT, "version": UPDATE}
REPLACE = {**TEXT, "required": False, "description": "被修订的材料版本"}
LIST = {"type": "array", "items": TEXT, "uniqueItems": True, "required": False}
CRITERIA = {"type": "object", "required": False, "fields": {
    "说明": TEXT, "来源": {**TEXT, "required": False},
    "类型": {"enum": ["整数", "数值", "布尔", "文本"], "required": False}}}
PLAN = {"条件": CRITERIA, "初答": {**TEXT, "required": False}, "priority": {"enum": ["高", "中", "低"]}, "rationale": TEXT,
        "depends_on": LIST, "materials": LIST}
ADJUST = {**PLAN, "status": {"enum": ["跟进", "等待材料", "暂缓", "放弃"]}}
ANSWER = {"kind": {"enum": ["直接", "推导"]}, "answer": TEXT, "explanation": TEXT,
          "materials": {**LIST, "required": True, "minItems": 1,
                        "description": "本次判断采用的材料版本"}}
OPTION = {**TEXT, "required": False}
FINDING = {"内容": TEXT, "来源": TEXT, "名称": OPTION, "修订": OPTION,
           "状态": {"enum": ["已核实", "待核实", "失效"], "default": "已核实"},
           "值": {"anyOf": [TEXT, {"type": "number"}, {"type": "boolean"}], "required": False}}
JUDGMENT = {"结论": TEXT, "依据": TEXT, "引用": LIST, "问题": OPTION,
            "类型": {"enum": ["直接", "推导"], "required": False}}
DIRECTION = {"问题": TEXT, "理由": TEXT, "优先级": {"enum": ["高", "中", "低"], "default": "中"},
             "必要": {"type": "boolean", "default": False}, "依赖": LIST, "引用": LIST, "条件": CRITERIA,
             "初答": OPTION, "状态": {"enum": ["跟进", "等待材料", "暂缓"], "default": "跟进"}}


def rows(fields):
    return {"type": "array", "items": {"type": "object", "fields": fields}, "required": False, "minItems": 1}


BUSINESS = {
    "提交进展": {"发现": rows(FINDING), "判断": {"type": "object", "fields": JUDGMENT, "required": False},
             "其他判断": rows(JUDGMENT), "后续问题": rows(DIRECTION),
             "阶段成果": {"type": "object", "required": False, "fields": {"结论": TEXT, "条件": TEXT, "引用": LIST}}},
    "记录发现": {"text": TEXT, "source": TEXT, "task": TASK, "replace": REPLACE,
             "名称": OPTION, "值": FINDING["值"], "状态": FINDING["状态"]},
    "提出假设": {"text": TEXT, "task": TASK, "replace": REPLACE,
             "challenge": {**TEXT, "required": False, "description": "被质疑的判断版本"}},
    "开辟方向": {**PLAN, "question": TEXT, "required": {"type": "boolean", "default": False}, "parent": TASK},
}
ACTIONS = {
    "fact": {**ENTRY, "source": TEXT},
    "reason": ENTRY,
    "relate": {**PAIR, "relation": {**TEXT, "description": "判断之间的支持或质疑，或事实间的实际联系"}},
    "link": {**PAIR, "evidence": TEXT},
    "post": {"id": TEXT, "question": TEXT, "version": UPDATE, "parent": TASK},
    "resolve": {"id": TEXT, "version": VERSION, "answer": TEXT, "basis": TEXT},
}


def maintenance(ctx):
    with closing(connect(ctx)) as db:
        return available(db)


def available(db):
    actions = {name: ACTIONS[name] for name in ("fact", "reason", "post")}
    counts = dict(db.execute("SELECT kind,count(*) FROM nodes GROUP BY kind"))
    if any(count >= 2 for count in counts.values()):
        actions["relate"] = ACTIONS["relate"]
    if len(counts) == 2:
        actions["link"] = ACTIONS["link"]
    if db.execute("SELECT 1 FROM conclusions UNION ALL SELECT 1 FROM grounded "
                  "WHERE EXISTS (SELECT 1 FROM board WHERE id!='root') LIMIT 1").fetchone():
        actions["resolve"] = ACTIONS["resolve"]
    return actions


def options(db):
    actions = dict(BUSINESS)
    judgments = {"提交进展": {
        "purpose": "新材料支持什么判断，哪些问题会改变决定？",
        "references": True,
        "context": {"委托": db.execute("SELECT question FROM board WHERE id='root'").fetchone()[0]},
        "guidance": ["判断代表已经核实的结论。条件性建议是阶段成果，待证事项可列为必要问题，明确核实条件。",
                     "阶段成果可以引用待核实的消息，正式判断只采纳已核实的证据。",
                     "判断和阶段成果默认采用本次随附的全部发现。引用可限定依据或选用已有材料。问题之间可相互依赖。"]}}

    rows = db.execute("SELECT * FROM schedule " + planner.ORDER)
    has_facts = db.execute("SELECT 1 FROM nodes WHERE kind='fact' LIMIT 1").fetchone()
    latest = materials(db)[:1]
    plan = {"purpose": "哪些问题会改变对委托的判断？可直接调查、提出反例或另开方向。",
            "guidance": ["能直接核实就回答。存在竞争解释或关键缺口时，把值得追查的问题和优先理由留给后续调查。"]}
    if latest:
        plan.update(purpose="这项发现会改变哪些判断，还有什么关键问题需要追查？", context=latest[0])
    for row in rows:
        key = row["id"]
        if key.startswith("assessment-") and row["state"] == "已核实":
            continue
        local = {k: row[k] for k in ("version", "priority", "state", "rationale", "required", "answer") if row[k] is not None}
        if row["criteria"]:
            local["条件"] = json.loads(row["criteria"])
        local["materials"] = materials(db, key)
        local["dependencies"] = planner.dependencies(db, key)
        if row["basis"] and row["state"] != "已核实":
            local["recheck"] = planner.token(db, row["basis"])
        if row["source"]:
            local["challenge"] = [planner.token(db, row[k]) for k in ("source", "target")]
        if key == "root" and not row["basis"]:
            judgments["开辟方向"] = plan
        if row["status"] == "可办理" and has_facts:
            name = "回答/" + key
            actions[name] = ANSWER
            judgments[name] = {"purpose": row["question"], "context": local, "references": True,
                               "guidance": ["区分原始记录、计算和猜测。核实结论的适用范围、推导和反例。"]}
        name = "调整/" + key
        actions[name] = ADJUST
        judgments[name] = {"purpose": "评估方向的价值、依赖与去留。" + row["question"],
                           "context": local, "references": True,
                           "guidance": ["结合对最终决定的影响和时限重排优先级。标准有变时说明理由。"]}
    judgments["记录发现"] = {"purpose": "新观察的出处和核实状态如何？", "references": True, "context": {}}
    judgments["提出假设"] = {"purpose": "有哪些可能的解释或反例？", "references": True, "context": {}}
    plan["references"] = True
    plan.setdefault("context", {})
    judgments.setdefault("开辟方向", plan)
    return actions, judgments


def observe(ctx):
    with closing(connect(ctx)) as db:
        if ctx.ref:
            return detail(db, ctx)
        actions, intelligence = options(db)
        return {**summary(db, ctx), "actions": actions, "intelligence": intelligence,
                "can_finish": not planner.gaps(db)}


def evaluate(ctx):
    with closing(connect(ctx)) as db:
        gaps = planner.gaps(db)
        if gaps or not ctx.is_delivery:
            return gaps
        if not ctx.values["result"].strip():
            gaps.append("缺少交付内容")
        root = db.execute("SELECT basis FROM board WHERE id='root'").fetchone()[0]
        root_token = planner.token(db, root)
        confirmed = {row[0] for row in db.execute("SELECT ref FROM confirmed")}
        basis = []
        for ref in ctx.values.get("basis", [root]):
            if ref.startswith("fact/"):
                return ["交付依据必须是已核实的结论。主问题的当前依据是 " + root_token]
            if "@" in ref and ref not in confirmed:
                match = next((item.key for item in planner.candidates(db, ref, "reason") if item.token == ref), None)
                if match not in confirmed:
                    return ["交付依据须为当前已核实的结论。主结论为 " + root_token]
                ref = match
            basis.append(ref)
        if root not in basis:
            gaps.append(f"交付依据缺少主问题已核实的结论 {root_token}")
        for ref in basis:
            if ref not in confirmed:
                gaps.append("补充的结论缺少当前依据或尚未核实")
        return gaps
