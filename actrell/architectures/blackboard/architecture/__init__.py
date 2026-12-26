"""A shared board with independently editable facts and reasoning."""

from contextlib import closing

from .queries import detail, summary
from .store import act as act
from .store import connect
from .store import initialize as initialize

TEXT = {"type": "string"}
VERSION = {"type": "integer", "minimum": 1}
UPDATE = {**VERSION, "required": False}
ENTRY = {"id": TEXT, "text": TEXT, "version": UPDATE}
PAIR = {"source": TEXT, "target": TEXT, "version": UPDATE}
ACTIONS = {
    "fact": {**ENTRY, "source": TEXT},
    "reason": ENTRY,
    "relate": {**PAIR, "relation": TEXT},
    "link": {**PAIR, "evidence": TEXT},
    "post": {"id": TEXT, "question": TEXT, "version": UPDATE},
    "resolve": {"id": TEXT, "version": VERSION, "answer": TEXT, "basis": TEXT},
}


def progress(db):
    """Derive the next available operations from current evidence, including after edits."""
    actions = {"post": ACTIONS["post"]}
    if not db.execute("SELECT 1 FROM board LIMIT 1").fetchone():
        return actions, "先 post 登记本次委托需要核实的问题"
    actions["fact"] = ACTIONS["fact"]
    if not db.execute("SELECT 1 FROM nodes WHERE kind='fact' LIMIT 1 OFFSET 1").fetchone():
        return actions, "用 fact 记录至少两项相关事实及出处"
    actions["relate"] = ACTIONS["relate"]
    if not db.execute("SELECT 1 FROM pairs LIMIT 1").fetchone():
        return actions, "用 relate 连接两个 fact 引用，说明事实关系"
    actions["reason"] = ACTIONS["reason"]
    if not db.execute("SELECT 1 FROM nodes WHERE kind='reason' LIMIT 1").fetchone():
        return actions, "用 reason 记录依据事实得出的中间判断"
    actions["link"] = ACTIONS["link"]
    if not db.execute("SELECT 1 FROM evidence LIMIT 1").fetchone():
        return actions, "用 link 从有关联的事实指向中间判断，说明依据"
    if not db.execute("SELECT 1 FROM conclusions LIMIT 1").fetchone():
        return actions, "用 reason 记录结论，relate 从有事实依据的中间判断指向结论，relation 填支持"
    actions["resolve"] = ACTIONS["resolve"]
    if db.execute("SELECT 1 FROM board WHERE answer IS NULL LIMIT 1").fetchone():
        return actions, "逐项 resolve，basis 从 conclusions 中选一个完整引用"
    return actions, None


def observe(ctx):
    with closing(connect(ctx)) as db:
        if ctx.ref:
            return detail(db, ctx)
        actions, gap = progress(db)
        view = summary(db, ctx)
        if "resolve" in actions:
            rows = db.execute("SELECT ref FROM conclusions ORDER BY ref LIMIT 10")
            view["conclusions"] = [row[0] for row in rows]
        if not gap:
            rows = db.execute("SELECT DISTINCT basis FROM board ORDER BY basis LIMIT 10")
            view["confirmed"] = [row[0] for row in rows]
        return {**view, "actions": actions, "can_finish": not gap}


def evaluate(ctx):
    with closing(connect(ctx)) as db:
        _, gap = progress(db)
        if gap:
            return [gap]
        if ctx.action != "finish":
            return []
        gaps = []
        if not ctx.values["result"].strip():
            gaps.append("result 填实际交付内容")
        confirmed = {row[0] for row in db.execute("SELECT basis FROM board WHERE basis IN conclusions")}
        for ref in ctx.values["basis"]:
            if ref not in confirmed:
                gaps.append(f"{ref} 缺少当前推导或黑板核实，basis 从 confirmed 中选取")
        return gaps
