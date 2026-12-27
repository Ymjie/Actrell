"""A shared board with independently editable facts and reasoning."""

from contextlib import closing

from . import planner
from .queries import detail, summary
from .business import act as act
from .store import connect
from .store import initialize as initialize

TEXT = {"type": "string"}
VERSION = {"type": "integer", "minimum": 1}
UPDATE = {**VERSION, "required": False}
TASK = {**TEXT, "required": False, "description": "所属问题，默认为主问题"}
ENTRY = {"id": TEXT, "text": TEXT, "version": UPDATE, "task": TASK}
PAIR = {"source": TEXT, "target": TEXT, "version": UPDATE}
LIST = {"type": "array", "items": TEXT, "uniqueItems": True, "required": False}
CRITERIA = {"type": "object", "required": False, "fields": {
    "说明": TEXT, "来源": {**TEXT, "required": False},
    "类型": {"enum": ["整数", "数值", "布尔", "文本"], "required": False}}}
OPTION = {**TEXT, "required": False}
FINDING = {"内容": TEXT, "来源": TEXT, "名称": OPTION, "修订": OPTION, "问题": OPTION,
           "状态": {"enum": ["已核实", "待核实", "失效"], "default": "已核实"},
           "值": {"anyOf": [TEXT, {"type": "number"}, {"type": "boolean"}], "required": False}}
JUDGMENT = {"结论": TEXT, "依据": TEXT, "引用": LIST, "问题": OPTION,
            "类型": {"enum": ["直接", "推导"], "required": False}}
DIRECTION = {"问题": TEXT, "理由": TEXT, "优先级": {"enum": ["高", "中", "低"], "default": "中"},
             "必要": {"type": "boolean", "default": False}, "上级": OPTION, "依赖": LIST, "引用": LIST, "条件": CRITERIA,
             "初答": OPTION, "状态": {"enum": ["跟进", "等待材料", "暂缓"], "default": "跟进"}}


def rows(fields):
    return {"type": "array", "items": {"type": "object", "fields": fields}, "required": False, "minItems": 1}


BUSINESS = {
    "提交进展": {
        "发现": rows(FINDING),
        "假设": {"type": "object", "required": False, "fields": {
            "内容": TEXT, "问题": OPTION, "修订": OPTION, "质疑": OPTION}},
        "后续问题": rows(DIRECTION),
        "判断": {"required": False, "anyOf": [
            {"type": "object", "fields": JUDGMENT},
            {"type": "array", "items": {"type": "object", "fields": JUDGMENT}, "minItems": 1},
        ]},
        "阶段成果": {"type": "object", "required": False, "fields": {"结论": TEXT, "条件": TEXT, "引用": LIST}},
    },
    "调整方向": {
        "问题": TEXT, "理由": TEXT, "优先级": {"enum": ["高", "中", "低"]},
        "状态": {"enum": ["跟进", "等待材料", "暂缓", "放弃"]},
        "初答": OPTION, "条件": CRITERIA, "引用": LIST, "依赖": LIST,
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


def observe(ctx):
    with closing(connect(ctx)) as db:
        if ctx.ref:
            return detail(db, ctx)
        state = summary(db, ctx)
        intelligence = {
            "提交进展": {
                "purpose": "新发现支持什么判断，有哪些反例或值得追查的问题？",
                "context": {}, "references": True,
                "guidance": ["判断代表已经核实的结论。条件性建议是阶段成果，待证事项可列为必要问题。",
                             "阶段成果可引用待核实的消息。正式判断只采纳已核实的证据。",
                             "默认采用本次随附的发现。引用可限定依据。问题默认指主问题，同一问题的末项是当前结论。"],
            },
            "调整方向": {
                "purpose": "哪些疑问会改变决定，如何重排优先级、改变核实标准或改道？",
                "context": {}, "references": True,
                "guidance": ["考虑影响与时限，说明选择理由。前置问题核实后解除等待。"],
            },
        }
        return {**state, "actions": BUSINESS, "intelligence": intelligence,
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
            if ref not in confirmed:
                match = next((item.key for item in planner.candidates(db, ref, "reason") if ref in (item.token, item.short)), None)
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
