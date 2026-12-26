"""Read only the requested neighborhood or a page of changes."""

import json

from actrell import InvalidRequest


def rows(db, sql, params, ctx):
    items = [dict(row) for row in db.execute(sql + " LIMIT ? OFFSET ?", (*params, ctx.limit + 1, ctx.offset))]
    result = {"items": items[:ctx.limit]}
    if len(items) > ctx.limit:
        result["next_offset"] = ctx.offset + ctx.limit
    return result


def summary(db, ctx):
    questions = db.execute("SELECT id,question,version FROM board WHERE answer IS NULL ORDER BY id LIMIT 5")
    result = {"pending": [dict(row) for row in questions], "refs": ["papers", "theses", "board", "edits"]}
    if ctx.since is not None:
        result["edits"] = detail(db, ctx, "edits")
    return result


def detail(db, ctx, ref=None):
    kind, _, key = (ref or ctx.ref).partition("/")
    if kind == "edits":
        events = rows(db, "SELECT revision,action,payload FROM edits WHERE revision>? ORDER BY revision",
                      (ctx.since or 0,), ctx)
        for event in events["items"]:
            event["payload"] = json.loads(event["payload"])
        return events
    if kind in ("papers", "theses", "board"):
        return rows(db, f"SELECT * FROM {kind} WHERE revision>? ORDER BY id", (ctx.since or 0,), ctx)
    table = {"paper": "papers", "thesis": "theses", "note": "board"}.get(kind)
    entry = table and db.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone()
    if not entry:
        raise InvalidRequest("未知引用，请查 papers、theses 或 board", field="ref")
    result = dict(entry)
    if kind != "note":
        edges = "citations" if kind == "paper" else "arguments"
        result[edges] = rows(db, f"SELECT * FROM {edges} WHERE source=? OR target=? ORDER BY rowid", (key, key), ctx)
        result["links"] = rows(db, f"SELECT * FROM links WHERE {kind}=? ORDER BY paper, thesis", (key,), ctx)
    return result
