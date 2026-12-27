"""Optional SQLite services for architecture authors. Independent of kernel storage."""

from contextlib import closing, contextmanager
from pathlib import Path

from ..kernel.errors import DeclarationError, RequestConflict
from ..kernel.values import canonical, decode, plain


class Database:
    def __init__(self, filename):
        if not filename or Path(filename).name != filename or filename in (".", ".."):
            raise ValueError("expected a database filename")
        self.filename = filename

    @contextmanager
    def _open(self, ctx, mode):
        import sqlite3

        path = ctx.data_dir / self.filename
        if path.is_symlink():
            raise DeclarationError("expected an instance-local database")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    def read(self, ctx):
        return self._open(ctx, "ro")

    @contextmanager
    def initialize(self, ctx):
        with self._open(ctx, "rwc") as db:
            db.execute("""CREATE TABLE actrell_commits(
                request TEXT PRIMARY KEY, revision INTEGER UNIQUE, action TEXT,
                payload TEXT, result TEXT, state TEXT)""")
            yield db

    def apply(self, ctx, update):
        """Commit the callback's changes, result and post-state as one idempotent edit."""
        if not ctx.request_id or not ctx.action:
            raise DeclarationError("Database.apply requires an operation context")
        revision = ctx.revision + 1
        payload = canonical(ctx.values)
        with self._open(ctx, "rw") as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT * FROM actrell_commits WHERE request=?", (ctx.request_id,)).fetchone()
            if previous:
                if (previous["revision"], previous["action"], previous["payload"]) != (revision, ctx.action, payload):
                    raise RequestConflict(ctx.request_id)
                ctx.state.clear()
                ctx.state.update(decode(previous["state"]))
                return decode(previous["result"])
            result = plain(update(db, ctx, revision))
            if result is None:
                result = {}
            if not isinstance(result, dict):
                raise DeclarationError("update must return an object")
            db.execute("INSERT INTO actrell_commits VALUES (?,?,?,?,?,?)",
                       (ctx.request_id, revision, ctx.action, payload, canonical(result), canonical(ctx.state)))
            return result


def page(db, ctx, sql, params=()):
    """Page an ordered SELECT. Bind any revision predicate with ctx.since in params."""
    cursor = db.execute(sql + " LIMIT ? OFFSET ?", (*params, ctx.limit + 1, ctx.offset))
    rows = [dict(row) for row in cursor]
    result = {"items": rows[:ctx.limit]}
    if len(rows) > ctx.limit:
        result["next_offset"] = ctx.offset + ctx.limit
    return result
