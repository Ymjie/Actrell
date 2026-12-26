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


def observe(ctx):
    with closing(connect(ctx)) as db:
        if ctx.ref:
            return detail(db, ctx)
        actions = ACTIONS.copy()
        counts = dict(db.execute("SELECT kind,count(*) FROM nodes GROUP BY kind"))
        if len(counts) < 2:
            del actions["link"]
        if max(counts.values(), default=0) < 2:
            del actions["relate"]
        if not counts or not db.execute("SELECT 1 FROM board LIMIT 1").fetchone():
            del actions["resolve"]
        return {**summary(db, ctx), "actions": actions}


def evaluate(ctx):
    gaps = []
    with closing(connect(ctx)) as db:
        if db.execute("SELECT 1 FROM board WHERE answer IS NULL LIMIT 1").fetchone():
            gaps.append("核实 board 中的待解决事项")
        if ctx.action == "finish":
            if not ctx.values["result"].strip():
                gaps.append("result 填实际交付内容")
            grounded = {row[0] for row in db.execute("SELECT ref FROM grounded")}
            for ref in ctx.values["basis"]:
                if ref not in grounded:
                    gaps.append(f"{ref} 需要可追溯到事实的有效判断，basis 填 reason/编号")
        elif not db.execute("SELECT 1 FROM relations WHERE NOT stale AND evidence IS NOT NULL LIMIT 1").fetchone():
            gaps.append("用 link 说明事实如何支撑判断")
    return gaps
