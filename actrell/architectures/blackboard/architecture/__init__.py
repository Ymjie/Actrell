"""A shared board with independently editable facts and reasoning."""

from . import planner
from .queries import detail, summary
from .business import act as act
from .store import database
from .store import initialize as initialize

TEXT = {"type": "string"}
VERSION = {"type": "integer", "minimum": 1}
UPDATE = {**VERSION, "required": False}
TASK = {**TEXT, "required": False, "description": "所属问题，默认为主问题"}
ENTRY = {"id": TEXT, "text": TEXT, "version": UPDATE, "task": TASK}
PAIR = {"source": TEXT, "target": TEXT, "version": UPDATE}
LIST = {"type": "array", "items": TEXT, "uniqueItems": True, "required": False}
CRITERIA = {"type": "object", "required": False, "fields": {
    "说明": TEXT, "来源": {**TEXT, "required": False, "description": "仅在必须精确匹配来源全名时指定"},
    "类型": {"enum": ["整数", "数值", "布尔", "文本"], "required": False,
           "description": "约束同一条发现的值，须能提供这种类型的值"}}}
OPTION = {**TEXT, "required": False}
QUESTION = {**OPTION, "description": "问题短号或本批问题原名，默认主问题"}
FINDING = {"内容": TEXT, "来源": TEXT, "名称": OPTION, "修订": {**OPTION, "description": "待改正材料的短号"}, "问题": QUESTION,
           "状态": {"enum": ["已核实", "待核实", "失效"], "default": "已核实"},
           "值": {"anyOf": [TEXT, {"type": "number"}, {"type": "boolean"}], "required": False}}
JUDGMENT = {"结论": TEXT, "依据": TEXT, "引用": LIST, "问题": QUESTION,
            "类型": {"enum": ["直接", "推导"], "default": "推导"}}
DIRECTION = {"问题": TEXT, "理由": TEXT, "优先级": {"enum": ["高", "中", "低"], "default": "中"},
             "来源": {"enum": ["自主", "用户要求"], "default": "自主",
                    "description": "用户明确要求核实或自行拆解"},
             "必要": {"type": "boolean", "required": False, "description": "自主新增默认可选，用户明确要求核实的事项始终必要。"},
             "上级": OPTION, "依赖": LIST, "引用": LIST, "条件": CRITERIA,
             "初答": OPTION, "状态": {"enum": ["跟进", "等待材料", "暂缓"], "default": "跟进"}}


def rows(fields):
    return {"type": "array", "items": {"type": "object", "fields": fields}, "required": False, "minItems": 1}


BUSINESS = {
    "提交进展": {
        "发现": rows(FINDING),
        "假设": {"type": "object", "required": False, "fields": {
            "内容": TEXT, "问题": QUESTION, "修订": {**OPTION, "description": "待改正材料的短号"}, "质疑": {**OPTION, "description": "被质疑的已有判断短号"}}},
        "后续问题": rows(DIRECTION),
        "判断": {"required": False, "anyOf": [
            {"type": "object", "fields": JUDGMENT},
            {"type": "array", "items": {"type": "object", "fields": JUDGMENT}, "minItems": 1},
        ]},
        "阶段成果": {"type": "object", "required": False, "fields": {"结论": TEXT, "条件": TEXT, "引用": LIST}},
    },
    "调整方向": {
        "问题": {**TEXT, "description": "用已有问题短号或原名定位，调整时保留原题。"},
        "理由": TEXT, "优先级": {"enum": ["高", "中", "低"]},
        "状态": {"enum": ["跟进", "等待材料", "暂缓", "放弃"]},
        "必要": {"type": "boolean", "required": False}, "初答": OPTION, "条件": CRITERIA, "引用": LIST, "依赖": LIST,
    },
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
    with database.read(ctx) as db:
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


def observe(ctx):
    with database.read(ctx) as db:
        if ctx.ref:
            return detail(db, ctx)
        gaps = planner.gaps(db)
        signals = {}
        if gaps:
            signals["pending"] = {"count": len(gaps)}
        if db.execute("SELECT 1 FROM materials WHERE status='待核实' LIMIT 1").fetchone():
            signals["unverified"] = {}
        return {
            **summary(db, ctx), "signals": signals,
            "actions": BUSINESS,
            "can_finish": not gaps,
            # Each write resolves the selected objects in its transaction.
            "intelligence": {name: {"context": {}, "references": True} for name in BUSINESS},
        }


def evaluate(ctx):
    with database.read(ctx) as db:
        gaps = planner.gaps(db)
        if gaps or not ctx.is_delivery:
            return gaps
        if not ctx.values["result"].strip():
            gaps.append("请写明完成的成果或答案")
        if any(not value.strip() for value in ctx.values.get("artifacts", [])):
            gaps.append("成果引用须写明实际文件或验证记录")
        for ref in ctx.values.get("judgment_refs", []):
            current = db.execute("""SELECT ref FROM materials WHERE ref IN confirmed
                                    AND (short=? OR ref=? OR short||'@'||version=?)""", (ref, ref, ref)).fetchone()
            if not current:
                gaps.append(f"{ref[:80]} 需要已核实的判断短号。直接交付或沿用主结论时省略补充引用")
        return gaps
