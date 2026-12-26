"""Transactional graph storage. A request and its effects commit together."""

import json
import sqlite3
from contextlib import closing

from actrell import InvalidRequest


def connect(ctx, mode="ro"):
    path = (ctx.data_dir / "blackboard.sqlite").resolve()
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(ctx):
    with closing(connect(ctx, "rwc")) as db:
        db.executescript("""
            CREATE TABLE nodes(ref TEXT PRIMARY KEY, kind TEXT, text TEXT, source TEXT,
                               version INTEGER, revision INTEGER);
            CREATE TABLE edges(source TEXT REFERENCES nodes, target TEXT REFERENCES nodes,
                               relation TEXT, evidence TEXT, version INTEGER, revision INTEGER,
                               PRIMARY KEY(source,target));
            CREATE INDEX incoming ON edges(target);
            CREATE VIEW relations AS
                SELECT e.*, max(e.revision,s.revision,t.revision) AS changed,
                       e.revision < s.revision OR e.revision < t.revision AS stale
                FROM edges e JOIN nodes s ON s.ref=e.source JOIN nodes t ON t.ref=e.target;
            CREATE VIEW support AS
                SELECT source,target FROM relations WHERE NOT stale AND relation='支持'
                AND source LIKE 'reason/%';
            CREATE VIEW pairs AS
                SELECT source,target FROM relations WHERE NOT stale AND relation IS NOT NULL
                AND source LIKE 'fact/%';
            CREATE VIEW evidence AS
                SELECT source,target FROM relations WHERE NOT stale AND evidence IS NOT NULL
                AND source IN (SELECT source FROM pairs UNION SELECT target FROM pairs);
            CREATE VIEW conclusions AS
                WITH RECURSIVE proof(root,ref) AS (
                    SELECT target,target FROM evidence
                    UNION
                    SELECT p.root,s.target FROM support s JOIN proof p ON s.source=p.ref
                ) SELECT DISTINCT ref FROM proof WHERE root<>ref;
            CREATE VIEW dependencies AS
                SELECT source,target FROM pairs UNION SELECT target,source FROM pairs
                UNION SELECT source,target FROM evidence UNION SELECT source,target FROM support;
            CREATE TABLE board(id TEXT PRIMARY KEY, question TEXT, answer TEXT, basis TEXT REFERENCES nodes,
                               version INTEGER, revision INTEGER);
            CREATE INDEX tracked ON board(basis);
            CREATE INDEX pending ON board(id) WHERE answer IS NULL;
            CREATE TABLE edits(request TEXT PRIMARY KEY, revision INTEGER UNIQUE, action TEXT,
                               payload TEXT, result TEXT);
        """)


def reopen(db, revision, source, target=None):
    # Compute the dependency closure before a node edit makes its outgoing edges stale.
    db.execute("""
        WITH RECURSIVE affected(ref) AS (
            SELECT ? UNION SELECT ?
            UNION SELECT d.target FROM dependencies d JOIN affected a ON d.source=a.ref
        ) UPDATE board SET answer=NULL,version=version+1,revision=?
          WHERE answer IS NOT NULL AND basis IN (SELECT ref FROM affected)
    """, (source, target, revision))
    return db.execute("SELECT changes()").fetchone()[0]


def check_version(row, values, ref):
    current = row["version"] if row else None
    if current != values.get("version"):
        raise InvalidRequest("按当前版本更新，创建时省略 version", code="board.conflict", field="version",
                             current=current, ref=ref)
    return (current or 0) + 1


def node(db, kind, values, revision):
    ref = kind + "/" + values["id"]
    old = db.execute("SELECT version FROM nodes WHERE ref=?", (ref,)).fetchone()
    version = check_version(old, values, ref)
    reopened = reopen(db, revision, ref) if old else 0
    db.execute("""
        INSERT INTO nodes VALUES (?,?,?,?,?,?) ON CONFLICT(ref) DO UPDATE SET
        text=excluded.text,source=excluded.source,version=excluded.version,revision=excluded.revision
    """, (ref, kind, values["text"], values.get("source"), version, revision))
    return {"ref": ref, "version": version, "reopened": reopened}


def edge(db, action, values, revision):
    source, target = values["source"], values["target"]
    if source == target:
        raise InvalidRequest("两个端点须不同", field="target")
    for field in ("source", "target"):
        if not db.execute("SELECT 1 FROM nodes WHERE ref=?", (values[field],)).fetchone():
            raise InvalidRequest("填已有节点的完整 ref", field=field, code="board.reference")
    origin, destination = source.partition("/")[0], target.partition("/")[0]
    if action == "link":
        if (origin, destination) != ("fact", "reason"):
            raise InvalidRequest("link 从 fact 指向 reason", field="source" if origin != "fact" else "target")
    elif origin != destination:
        raise InvalidRequest("relate 使用同类端点，跨图用 link", field="target")
    elif origin == "reason" and values["relation"] not in ("支持", "质疑"):
        raise InvalidRequest("判断间填支持或质疑", field="relation", expected=["支持", "质疑"])
    old = db.execute("SELECT version FROM edges WHERE source=? AND target=?", (source, target)).fetchone()
    version = check_version(old, values, source)
    reopened = reopen(db, revision, source, target)
    db.execute("""
        INSERT INTO edges VALUES (?,?,?,?,?,?) ON CONFLICT(source,target) DO UPDATE SET
        relation=excluded.relation,evidence=excluded.evidence,version=excluded.version,revision=excluded.revision
    """, (source, target, values.get("relation"), values.get("evidence"), version, revision))
    return {"source": source, "target": target, "version": version, "reopened": reopened}


def note(db, action, values, revision):
    key = values["id"]
    ref = "note/" + key
    old = db.execute("SELECT version FROM board WHERE id=?", (key,)).fetchone()
    version = check_version(old, values, ref)
    if action == "post":
        db.execute("""
            INSERT INTO board VALUES (?,?,NULL,NULL,?,?) ON CONFLICT(id) DO UPDATE SET
            question=excluded.question,answer=NULL,basis=NULL,version=excluded.version,revision=excluded.revision
        """, (key, values["question"], version, revision))
        return {"ref": ref, "version": version}
    basis = values["basis"]
    if not db.execute("SELECT 1 FROM conclusions WHERE ref=?", (basis,)).fetchone():
        raise InvalidRequest("basis 填经过事实关联和推导的结论引用，见 conclusions", field="basis")
    db.execute("UPDATE board SET answer=?,basis=?,version=?,revision=? WHERE id=?",
               (values["answer"], basis, version, revision, key))
    return {"ref": ref, "version": version}


def update(db, action, values, revision):
    for field, value in values.items():
        if isinstance(value, str) and not value.strip():
            raise InvalidRequest("填写有效内容", field=field)
    key = values.get("id", "")
    if "/" in key or key.strip() != key:
        raise InvalidRequest("id 避免斜杠及首尾空格", field="id")
    if action in ("fact", "reason"):
        return node(db, action, values, revision)
    if action in ("link", "relate"):
        return edge(db, action, values, revision)
    return note(db, action, values, revision)


def act(ctx):
    with closing(connect(ctx, "rw")) as db, db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT result FROM edits WHERE request=?", (ctx.request_id,)).fetchone()
        if previous:
            return json.loads(previous[0])
        revision = ctx.revision + 1
        result = update(db, ctx.action, ctx.values, revision)
        db.execute("INSERT INTO edits VALUES (?,?,?,?,?)", (ctx.request_id, revision, ctx.action,
                   json.dumps(ctx.values, ensure_ascii=False), json.dumps(result, ensure_ascii=False)))
        return result
