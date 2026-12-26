"""Scholarly reference and argument graphs with a shared annotation board."""

import json
import sqlite3
from contextlib import closing

from actrell import InvalidRequest

from .queries import detail, summary

TEXT = {"type": "string", "minLength": 1}
VERSION = {"type": "integer", "minimum": 1}
UPDATE = {**VERSION, "required": False}
ENTRY = {"id": TEXT, "text": TEXT, "version": UPDATE}
PAIR = {"source": TEXT, "target": TEXT}
ACTIONS = {
    "paper": ENTRY, "thesis": ENTRY, "cite": PAIR,
    "relate": {**PAIR, "relation": {"enum": ["支持", "质疑"]}},
    "link": {"paper": TEXT, "thesis": TEXT, "evidence": TEXT, "version": UPDATE},
    "post": {"id": TEXT, "question": TEXT},
    "resolve": {"id": TEXT, "version": VERSION, "answer": TEXT, "basis": TEXT},
}


def connect(ctx, mode="ro"):
    path = (ctx.data_dir / "literature.sqlite").resolve()
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(ctx):
    with closing(connect(ctx, "rwc")) as db:
        db.executescript("""
            CREATE TABLE papers(id TEXT PRIMARY KEY, text TEXT, version INTEGER, revision INTEGER);
            CREATE TABLE theses(id TEXT PRIMARY KEY, text TEXT, version INTEGER, revision INTEGER);
            CREATE TABLE citations(source TEXT REFERENCES papers, target TEXT REFERENCES papers,
                                   revision INTEGER, PRIMARY KEY(source, target));
            CREATE TABLE arguments(source TEXT REFERENCES theses, target TEXT REFERENCES theses,
                                   relation TEXT, revision INTEGER, PRIMARY KEY(source, target, relation));
            CREATE TABLE evidence(paper TEXT REFERENCES papers, thesis TEXT REFERENCES theses,
                                  evidence TEXT, version INTEGER, revision INTEGER, PRIMARY KEY(paper, thesis));
            CREATE VIEW links AS SELECT e.*,
                e.revision < p.revision OR e.revision < t.revision AS stale
                FROM evidence e JOIN papers p ON p.id=e.paper JOIN theses t ON t.id=e.thesis;
            CREATE TABLE board(id TEXT PRIMARY KEY, question TEXT, answer TEXT, basis TEXT,
                               version INTEGER, revision INTEGER);
            CREATE TABLE edits(request TEXT PRIMARY KEY, revision INTEGER UNIQUE, action TEXT,
                               payload TEXT, result TEXT);
            CREATE INDEX cited ON citations(target);
            CREATE INDEX discussed ON arguments(target);
            CREATE INDEX supporting ON evidence(thesis);
            CREATE INDEX tracked ON board(basis);
            CREATE INDEX unresolved ON board(id) WHERE answer IS NULL;
        """)


def observe(ctx):
    with closing(connect(ctx)) as db:
        if ctx.ref:
            return detail(db, ctx)
        actions = ACTIONS.copy()
        for table, edge in (("papers", "cite"), ("theses", "relate")):
            entries = db.execute(f"SELECT id FROM {table} LIMIT 2").fetchall()
            if len(entries) < 2:
                del actions[edge]
            if not entries:
                actions.pop("link", None)
        if not db.execute("SELECT 1 FROM board LIMIT 1").fetchone():
            del actions["resolve"]
        return {**summary(db, ctx), "actions": actions}


def evaluate(ctx):
    with closing(connect(ctx)) as db:
        gaps = []
        if not db.execute("SELECT 1 FROM links WHERE NOT stale LIMIT 1").fetchone():
            gaps.append("请用 link 关联当前版本的文献与观点")
        if db.execute("SELECT 1 FROM board WHERE answer IS NULL LIMIT 1").fetchone():
            gaps.append("请核实黑板中待解决的问题")
        if ctx.action == "finish":
            for key in ctx.values["theses"]:
                if not db.execute("SELECT 1 FROM links WHERE thesis=? AND NOT stale", (key,)).fetchone():
                    gaps.append(f"观点 {key} 缺当前版本的文献依据，theses 填观点编号")
        return gaps


def update(db, action, values, revision):
    row = {**values, "revision": revision}
    if any(isinstance(v, str) and not v.strip() for v in values.values()):
        raise InvalidRequest("请填写有效内容")
    if action in ("paper", "thesis", "post") and "/" in values["id"]:
        raise InvalidRequest("编号不能含 /", field="id")
    affected = []
    if action in ("paper", "thesis"):
        table = "papers" if action == "paper" else "theses"
        affected.append(f"{action}/{row['id']}")
        if "version" in values:
            changed = db.execute(f"UPDATE {table} SET text=:text,version=version+1,revision=:revision "
                                 "WHERE id=:id AND version=:version", row)
            other = "thesis" if action == "paper" else "paper"
            affected.extend(other + "/" + item[0] for item in db.execute(
                f"SELECT {other} FROM evidence WHERE {action}=:id", row))
        else:
            changed = db.execute(f"INSERT INTO {table} VALUES (:id,:text,1,:revision)", row)
    elif action in ("cite", "relate"):
        if row["source"] == row["target"]:
            raise InvalidRequest("请选择另一个对象", field="target")
        if action == "cite":
            changed = db.execute("INSERT INTO citations VALUES (:source,:target,:revision)", row)
            prefix = "paper/"
        else:
            changed = db.execute("INSERT INTO arguments VALUES (:source,:target,:relation,:revision)", row)
            prefix = "thesis/"
        affected.extend([prefix + row["source"], prefix + row["target"]])
    elif action == "link":
        affected.extend(["paper/" + row["paper"], "thesis/" + row["thesis"]])
        if "version" in values:
            changed = db.execute("UPDATE evidence SET evidence=:evidence,version=version+1,revision=:revision "
                                 "WHERE paper=:paper AND thesis=:thesis AND version=:version", row)
        else:
            changed = db.execute("INSERT INTO evidence VALUES (:paper,:thesis,:evidence,1,:revision)", row)
    elif action == "post":
        changed = db.execute("INSERT INTO board VALUES (:id,:question,NULL,NULL,1,:revision)", row)
    else:
        kind, _, key = row["basis"].partition("/")
        table = {"paper": "papers", "thesis": "theses"}.get(kind)
        if not table or not db.execute(f"SELECT 1 FROM {table} WHERE id=?", (key,)).fetchone():
            raise InvalidRequest("填写有效的 paper/编号 或 thesis/编号", field="basis")
        changed = db.execute("UPDATE board SET answer=:answer,basis=:basis,version=version+1,revision=:revision "
                             "WHERE id=:id AND version=:version", row)
    if not changed.rowcount:
        raise InvalidRequest("请读取最新版本", field="version", code="board.conflict")
    reopened = 0
    for ref in affected:
        reopened += db.execute("UPDATE board SET answer=NULL,version=version+1,revision=? "
                               "WHERE basis=? AND answer IS NOT NULL", (revision, ref)).rowcount
    return {"updated": action, "reopened": reopened}


def act(ctx):
    with closing(connect(ctx, "rw")) as db, db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT result FROM edits WHERE request=?", (ctx.request_id,)).fetchone()
        if previous:
            return json.loads(previous[0])
        revision = ctx.revision + 1
        try:
            result = update(db, ctx.action, ctx.values, revision)
        except sqlite3.IntegrityError as error:
            raise InvalidRequest("检查重复编号、缺少的端点或已有关系", code="board.reference") from error
        db.execute("INSERT INTO edits VALUES (?,?,?,?,?)", (ctx.request_id, revision, ctx.action,
                   json.dumps(ctx.values, ensure_ascii=False), json.dumps(result)))
        return result
