"""Read a bounded page, a neighborhood or the change stream."""

import json

from actrell import InvalidRequest

from . import planner

AGENDA = """SELECT a.task,a.ref,a.target,a.version FROM agenda a
          JOIN nodes n ON n.ref=a.ref JOIN schedule s ON s.id=n.task
          WHERE s.state NOT IN ('暂缓','放弃') ORDER BY s.status='等待',s.score DESC,a.priority,a.ref,a.target"""


def materials(db, task=None):
    sql = "SELECT 'M'||rowid||'@'||version AS material,label,status,"
    sql += "substr(text,1,100) AS text,substr(source,1,80) AS source FROM nodes"
    if task is None:
        return [dict(row) for row in db.execute(sql + " ORDER BY revision DESC,ref LIMIT 5")]
    sql += """ WHERE task=:task OR ref IN (SELECT ref FROM pins WHERE task=:task)
               OR ref IN (SELECT source FROM board WHERE id=:task UNION SELECT target FROM board WHERE id=:task)
               ORDER BY revision DESC,ref LIMIT 5"""
    return [dict(row) for row in db.execute(sql, {"task": task})]


def page(db, ctx, sql, params=()):
    rows = db.execute(sql + " LIMIT ? OFFSET ?", (*params, ctx.limit + 1, ctx.offset))
    items = [dict(row) for row in rows]
    result = {"items": items[:ctx.limit]}
    if len(items) > ctx.limit:
        result["next_offset"] = ctx.offset + ctx.limit
    return result


def edits(db, ctx):
    result = page(db, ctx, "SELECT revision,action,payload FROM edits WHERE revision>? ORDER BY revision",
                  (ctx.since or 0,))
    for row in result["items"]:
        row["payload"] = json.loads(row["payload"])
    return result


def summary(db, ctx):
    result = {"refs": ["facts", "reasons", "edges", "board", "agenda", "grounded", "edits"]}
    pending = db.execute("SELECT id,version,substr(question,1,80) AS question,state,answer FROM schedule "
                         "WHERE required AND state!='已核实' " + planner.ORDER + " LIMIT 5")
    items = [dict(row) for row in pending]
    if items:
        result["pending"] = items
    recent = materials(db)
    if recent:
        result["recent"] = recent
    tasks = [{key: value for key, value in row.items() if value is not None}
             for row in map(dict, db.execute(AGENDA + " LIMIT 3"))]
    if tasks:
        result["agenda"] = tasks
    for name in ("conclusions", "confirmed"):
        refs = [row[0] for row in db.execute(f"SELECT ref FROM {name} ORDER BY ref LIMIT 10")]
        if refs:
            result[name] = refs
    if ctx.since is not None:
        result["edits"] = edits(db, ctx)
    return result


def detail(db, ctx):
    ref = ctx.ref
    since = ctx.since or 0
    if ref == "edits":
        return edits(db, ctx)
    if ref in ("facts", "reasons"):
        return page(db, ctx, "SELECT *,'M'||rowid||'@'||version AS material FROM nodes "
                    "WHERE kind=? AND revision>? ORDER BY ref", (ref[:-1], since))
    if ref == "agenda":
        return page(db, ctx, AGENDA)
    if ref in ("grounded", "conclusions", "confirmed"):
        return page(db, ctx, f"SELECT * FROM nodes WHERE ref IN {ref} ORDER BY ref")
    if ref == "edges":
        return page(db, ctx, "SELECT * FROM relations WHERE changed>? ORDER BY source,target", (since,))
    if ref == "board":
        return page(db, ctx, "SELECT * FROM schedule WHERE revision>? " + planner.ORDER, (since,))
    if ref.startswith("note/"):
        row = db.execute("SELECT * FROM schedule WHERE id=?", (ref[5:],)).fetchone()
        if row:
            nodes = page(db, ctx, "SELECT ref,version FROM nodes WHERE task=? ORDER BY ref", (ref[5:],))
            return {**dict(row), "nodes": nodes, "dependencies": planner.dependencies(db, ref[5:]),
                    "materials": materials(db, ref[5:])}
    if not ref.startswith(("fact/", "reason/")):
        ref = ctx.resolve(ref, planner.candidates(db, ref), field="ref").key
    node = db.execute("SELECT * FROM nodes WHERE ref=?", (ref,)).fetchone()
    if node:
        adjacent = page(db, ctx, "SELECT * FROM relations WHERE source=? OR target=? ORDER BY source,target",
                        (ref, ref))
        return {**dict(node), "edges": adjacent}
    raise InvalidRequest("未知的资料引用", field="ref", code="reference.unknown", ref=ref)
