"""Read a bounded page, a neighborhood or the change stream."""

import json

from actrell import InvalidRequest

from . import planner

AGENDA = """SELECT a.task,a.ref,a.target,a.version FROM agenda a
          JOIN nodes n ON n.ref=a.ref JOIN schedule s ON s.id=n.task
          WHERE s.state NOT IN ('暂缓','放弃') ORDER BY s.status='等待',s.score DESC,a.priority,a.ref,a.target"""


def materials(db, task=None):
    sql = "SELECT short AS material,label,status,"
    sql += "substr(text,1,100) AS text,substr(source,1,80) AS source FROM materials"
    if task is None:
        return [{k: v for k, v in dict(row).items() if v is not None}
                for row in db.execute(sql + " ORDER BY revision DESC,ref LIMIT 2")]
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


def stages(db, ctx, *, latest=False):
    rows = db.execute("""SELECT revision,result,stale FROM stages JOIN edits USING(revision)
                         ORDER BY revision DESC LIMIT ? OFFSET ?""",
                      (1, 0) if latest else (ctx.limit + 1, ctx.offset))
    items = [{"revision": r["revision"], "状态": "重新核实" if r["stale"] else "当前",
              **json.loads(r["result"])["stage"]} for r in rows]
    result = {"items": items[:ctx.limit]}
    if len(items) > ctx.limit:
        result["next_offset"] = ctx.offset + ctx.limit
    return result


def summary(db, ctx):
    result = {"refs": ["facts", "reasons", "board", "stages", "edits"]}
    latest = stages(db, ctx, latest=True)["items"]
    if latest:
        result["stage"] = latest[0]
    pending = db.execute("SELECT short AS id,substr(question,1,80) AS question,state,required,origin,priority,criteria,substr(answer,1,80) AS answer FROM schedule "
                         "WHERE (id!='root' OR state!='待调查') AND state NOT IN ('已核实','放弃','暂缓') " + planner.ORDER + " LIMIT 5")
    items = [{k: v for k, v in dict(row).items() if v is not None} for row in pending]
    for item in items:
        if "criteria" in item:
            item["criteria"] = json.loads(item["criteria"])
    if items:
        result["pending"] = items
    primary = db.execute("SELECT answer,basis FROM board WHERE id='root' AND state='已核实'").fetchone()
    if primary:
        result["主结论"] = {"内容": primary["answer"][:200], "引用": planner.token(db, primary["basis"])}
    recent = materials(db)
    if recent:
        result["recent"] = recent
    leads = db.execute(AGENDA + " LIMIT 3")
    directions = [{"问题": row["task"], "相关": [planner.token(db, row[k]) for k in ("ref", "target") if row[k]]}
                  for row in leads]
    if directions:
        result["线索"] = directions
    if ctx.since is not None:
        result["edits"] = edits(db, ctx)
    return result


def show_delivery(row, ctx):
    if row["id"] == "root" and ctx.delivery and not row["basis"]:
        row.update(state="已交付", answer=ctx.delivery["result"])
        if "status" in row:
            row["status"] = "已回答"


def detail(db, ctx):
    ref = ctx.ref
    since = ctx.since or 0
    if ref == "stages":
        return stages(db, ctx)
    if ref == "edits":
        return edits(db, ctx)
    if ref in ("facts", "reasons"):
        result = page(db, ctx, "SELECT label,text,source,status,value,short AS material FROM materials "
                      "WHERE kind=? AND revision>? ORDER BY revision,short", (ref[:-1], since))
        for row in result["items"]:
            row["value"] = json.loads(row["value"])
        return result
    if ref == "agenda":
        return page(db, ctx, AGENDA)
    if ref in ("grounded", "conclusions", "confirmed"):
        return page(db, ctx, f"SELECT * FROM nodes WHERE ref IN {ref} ORDER BY ref")
    if ref == "edges":
        return page(db, ctx, "SELECT * FROM relations WHERE changed>? ORDER BY source,target", (since,))
    if ref == "board":
        result = page(db, ctx, "SELECT id,short,question,(SELECT 'Q'||rowid FROM board WHERE id=s.parent) AS parent,"
                      "priority,required,origin,state,answer,rationale,criteria,basis FROM schedule s WHERE revision>? " + planner.ORDER, (since,))
        for row in result["items"]:
            show_delivery(row, ctx)
            if row["criteria"]:
                row["criteria"] = json.loads(row["criteria"])
            if row["basis"]:
                row["basis"] = planner.token(db, row["basis"])
            row["dependencies"] = planner.dependencies(db, row["id"])
            row["id"] = row.pop("short")
        return result
    if ref.startswith("Q") and ref[1:].isdecimal():
        row = db.execute("SELECT * FROM schedule WHERE short=?", (ref,)).fetchone()
        if row:
            row = dict(row)
            show_delivery(row, ctx)
            return {"问题": row["question"], "调度": row["status"], "状态": row["state"], "回答": row["answer"], "必要": bool(row["required"]), "来源": row["origin"],
                    "优先级": row["priority"], "理由": row["rationale"], "材料": materials(db, row["id"]),
                    "条件": json.loads(row["criteria"]) if row["criteria"] else None,
                    "依赖": planner.dependencies(db, row["id"])}
    if ref.startswith("note/"):
        row = db.execute("SELECT * FROM schedule WHERE id=?", (ref[5:],)).fetchone()
        if row:
            row = dict(row)
            show_delivery(row, ctx)
            nodes = page(db, ctx, "SELECT ref,version FROM nodes WHERE task=? ORDER BY ref", (ref[5:],))
            return {**row, "nodes": nodes, "dependencies": planner.dependencies(db, ref[5:]),
                    "materials": materials(db, ref[5:])}
    if not ref.startswith(("fact/", "reason/")):
        item = ctx.resolve(ref, planner.candidates(db, ref), field="ref")
        row = db.execute("SELECT * FROM nodes WHERE ref=?", (item.key,)).fetchone()
        refs = db.execute("""SELECT n.short FROM relations r JOIN materials n ON n.ref=r.source
                            WHERE r.target=? AND NOT r.stale AND (r.evidence IS NOT NULL OR r.relation='支持')""",
                          (item.key,))
        return {"material": item.short, "内容": row["text"], "来源": row["source"], "状态": row["status"],
                "值": json.loads(row["value"]), "依据": [r[0] for r in refs]}
    node = db.execute("SELECT * FROM nodes WHERE ref=?", (ref,)).fetchone()
    if node:
        adjacent = page(db, ctx, "SELECT * FROM relations WHERE source=? OR target=? ORDER BY source,target",
                        (ref, ref))
        return {**dict(node), "edges": adjacent}
    raise InvalidRequest("未知的资料引用", field="ref", code="reference.unknown", ref=ref)
