"""A shared board with independently editable facts and reasoning."""

from contextlib import closing

from . import planner
from .queries import detail, summary
from .store import act as act
from .store import connect
from .store import initialize as initialize

TEXT = {"type": "string"}
VERSION = {"type": "integer", "minimum": 1}
UPDATE = {**VERSION, "required": False}
TASK = {**TEXT, "required": False, "description": "黑板任务 id，默认 root"}
ENTRY = {"id": TEXT, "text": TEXT, "version": UPDATE, "task": TASK}
PAIR = {"source": TEXT, "target": TEXT, "version": UPDATE}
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


def observe(ctx):
    with closing(connect(ctx)) as db:
        if ctx.ref:
            return detail(db, ctx)
        return {**summary(db, ctx), "actions": available(db), "can_finish": not planner.gaps(db)}


def evaluate(ctx):
    with closing(connect(ctx)) as db:
        gaps = planner.gaps(db)
        if gaps or ctx.action != "finish":
            return gaps
        if not ctx.values["result"].strip():
            gaps.append("result 填实际交付内容")
        root = db.execute("SELECT basis FROM board WHERE id='root'").fetchone()[0]
        if root not in ctx.values["basis"]:
            gaps.append(f"basis 须含主任务已核实的 {root}")
        confirmed = {row[0] for row in db.execute("SELECT ref FROM confirmed")}
        for ref in ctx.values["basis"]:
            if ref not in confirmed:
                gaps.append(f"{ref} 缺少当前推导或黑板核实，basis 从 confirmed 中选取")
        return gaps
