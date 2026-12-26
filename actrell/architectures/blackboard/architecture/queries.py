"""Read a bounded page, a neighborhood or the change stream."""

import json

from actrell import InvalidRequest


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
    result = {"refs": ["facts", "reasons", "edges", "board", "edits"]}
    pending = db.execute("SELECT id,version,substr(question,1,120) AS question FROM board "
                         "WHERE answer IS NULL ORDER BY id LIMIT 5")
    items = [dict(row) for row in pending]
    if items:
        result["pending"] = items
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
    if ref == "conclusions":
        return page(db, ctx, "SELECT * FROM nodes WHERE ref IN conclusions ORDER BY ref")
    if ref == "confirmed":
        return page(db, ctx, "SELECT * FROM nodes WHERE ref IN conclusions "
                             "AND ref IN (SELECT basis FROM board WHERE answer IS NOT NULL) ORDER BY ref")
    if ref == "edges":
        return page(db, ctx, "SELECT * FROM relations WHERE changed>? ORDER BY source,target", (since,))
    if ref == "board":
        return page(db, ctx, "SELECT * FROM board WHERE revision>? ORDER BY id", (since,))
    if ref.startswith("note/"):
        row = db.execute("SELECT * FROM board WHERE id=?", (ref[5:],)).fetchone()
        if row:
            return dict(row)
    node = db.execute("SELECT * FROM nodes WHERE ref=?", (ref,)).fetchone()
    if node:
        adjacent = page(db, ctx, "SELECT * FROM relations WHERE source=? OR target=? ORDER BY source,target",
                        (ref, ref))
        return {**dict(node), "edges": adjacent}
    raise InvalidRequest("未知引用，查 facts、reasons、edges、board、conclusions 或 confirmed", field="ref", ref=ref)
