"""Read a bounded page, a neighborhood or the change stream."""

import json

from actrell import InvalidRequest

AGENDA = "SELECT task,ref,target,version FROM agenda ORDER BY priority,ref,target"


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
    pending = db.execute("SELECT id,version,substr(question,1,80) AS question FROM board "
                         "WHERE answer IS NULL ORDER BY id!='root',id LIMIT 5")
    items = [dict(row) for row in pending]
    if items:
        result["pending"] = items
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
        return page(db, ctx, "SELECT * FROM nodes WHERE kind=? AND revision>? ORDER BY ref", (ref[:-1], since))
    if ref == "agenda":
        return page(db, ctx, AGENDA)
    if ref in ("grounded", "conclusions", "confirmed"):
        return page(db, ctx, f"SELECT * FROM nodes WHERE ref IN {ref} ORDER BY ref")
    if ref == "edges":
        return page(db, ctx, "SELECT * FROM relations WHERE changed>? ORDER BY source,target", (since,))
    if ref == "board":
        return page(db, ctx, "SELECT * FROM board WHERE revision>? ORDER BY id", (since,))
    if ref.startswith("note/"):
        row = db.execute("SELECT * FROM board WHERE id=?", (ref[5:],)).fetchone()
        if row:
            nodes = page(db, ctx, "SELECT ref,version FROM nodes WHERE task=? ORDER BY ref", (ref[5:],))
            return {**dict(row), "nodes": nodes}
    node = db.execute("SELECT * FROM nodes WHERE ref=?", (ref,)).fetchone()
    if node:
        adjacent = page(db, ctx, "SELECT * FROM relations WHERE source=? OR target=? ORDER BY source,target",
                        (ref, ref))
        return {**dict(node), "edges": adjacent}
    raise InvalidRequest("查 facts、reasons、edges、board、agenda、grounded、conclusions 或 confirmed", field="ref", ref=ref)
