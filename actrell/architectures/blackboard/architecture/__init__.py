"""A shared board with independently editable facts and reasoning."""

from contextlib import closing

from . import planner
from .queries import detail, materials, summary
from .store import act as act
from .store import connect
from .store import initialize as initialize

TEXT = {"type": "string"}
VERSION = {"type": "integer", "minimum": 1}
UPDATE = {**VERSION, "required": False}
TASK = {**TEXT, "required": False, "description": "黑板任务 id，默认 root"}
ENTRY = {"id": TEXT, "text": TEXT, "version": UPDATE, "task": TASK}
PAIR = {"source": TEXT, "target": TEXT, "version": UPDATE}
OPTION = {**TEXT, "required": False}
LIST = {"type": "array", "items": TEXT, "uniqueItems": True, "required": False}
PLAN = {"priority": {"enum": ["高", "中", "低"]}, "rationale": TEXT,
        "depends_on": LIST, "materials": LIST}
ADJUST = {**PLAN, "status": {"enum": ["跟进", "暂缓", "放弃"]}}
ANSWER = {"kind": {"enum": ["直接", "推导"]}, "answer": TEXT, "explanation": TEXT,
          "materials": {**LIST, "required": True, "minItems": 1,
                        "description": "直接选一条 fact，推导至少两条 fact，可附已核实的分支结论。保留 @版本"}}
BUSINESS = {
    "记录发现": {"text": TEXT, "source": TEXT, "task": TASK, "replace": OPTION},
    "提出假设": {"text": TEXT, "task": TASK, "challenge": OPTION, "replace": OPTION},
    "开辟方向": {**PLAN, "question": TEXT, "required": {"type": "boolean", "default": False}, "parent": TASK},
}
ACTIONS = {
    "fact": {**ENTRY, "source": TEXT},
    "reason": ENTRY,
    "relate": {**PAIR, "relation": {**TEXT, "description": "判断间填「支持」或「质疑」，事实间描述关系"}},
    "link": {**PAIR, "evidence": TEXT},
    "post": {"id": TEXT, "question": TEXT, "version": UPDATE, "parent": TASK},
    "resolve": {"id": TEXT, "version": VERSION, "answer": TEXT, "basis": TEXT},
}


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
    judgments = {}
    rows = db.execute("SELECT * FROM schedule " + planner.ORDER)
    has_facts = db.execute("SELECT 1 FROM nodes WHERE kind='fact' LIMIT 1").fetchone()
    latest = materials(db)[:1]
    plan = {"purpose": "哪些问题会改变对委托的判断？可直接调查、提出反例或另开方向。",
            "guidance": ["能直接核实就回答。存在竞争解释或关键缺口时，把值得追查的问题和优先理由留给后续调查。"]}
    if latest:
        plan.update(purpose="这项发现会改变哪些判断，还有什么关键问题需要追查？", context=latest[0])
    for row in rows:
        key = row["id"]
        local = {k: row[k] for k in ("version", "priority", "status", "rationale", "required") if row[k] is not None}
        local["materials"] = materials(db, key)
        local["dependencies"] = planner.dependencies(db, key)
        if row["basis"] and not row["answer"]:
            local["recheck"] = row["basis"]
        if row["source"]:
            local["challenge"] = [row["source"], row["target"]]
        if key == "root" and not row["basis"]:
            judgments["开辟方向"] = plan
        if row["status"] == "可办理" and has_facts:
            name = "回答/" + key
            actions[name] = ANSWER
            judgments[name] = {"purpose": row["question"], "context": local,
                               "guidance": ["区分原始记录、计算和猜测。在 explanation 中说明推导，核对是否有反例。"]}
        if key != "root" and not row["source"]:
            name = "调整/" + key
            actions[name] = ADJUST
            judgments[name] = {"purpose": "评估方向的价值、依赖与去留。" + row["question"], "context": local}
    judgments.setdefault("开辟方向", plan)
    return actions, judgments


def observe(ctx):
    with closing(connect(ctx)) as db:
        if ctx.ref:
            return detail(db, ctx)
        actions, intelligence = options(db)
        editing = available(db)
        return {**summary(db, ctx), "actions": {**actions, **editing}, "intelligence": intelligence,
                "on_demand": list(editing),
                "can_finish": not planner.gaps(db)}


def evaluate(ctx):
    with closing(connect(ctx)) as db:
        gaps = planner.gaps(db)
        if gaps or ctx.action != "finish":
            return gaps
        if not ctx.values["result"].strip():
            gaps.append("result 填实际交付内容")
        root = db.execute("SELECT basis FROM board WHERE id='root'").fetchone()[0]
        confirmed = {row[0] for row in db.execute("SELECT ref FROM confirmed")}
        basis = []
        for ref in ctx.values.get("basis", [root]):
            if ref.startswith("fact/"):
                return ["finish 只需 result。可选 basis 从 confirmed 复制结论，主任务依据是 " + root]
            if "@" in ref and ref not in confirmed:
                ref = planner.material(db, ref, "basis", "reason")
            basis.append(ref)
        if root not in basis:
            gaps.append(f"basis 须含主任务已核实的 {root}")
        for ref in basis:
            if ref not in confirmed:
                gaps.append(f"{ref} 缺少当前推导或黑板核实，basis 从 confirmed 中选取")
        return gaps
