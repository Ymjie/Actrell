"""Maintain commitments on the board and derive optional work from the live graphs."""

import json

from actrell import InvalidRequest, Reference


def initialize(db, task):
    db.executescript("""
        CREATE TABLE board(
            id TEXT PRIMARY KEY, parent TEXT REFERENCES board, question TEXT,
            source TEXT REFERENCES nodes, target TEXT REFERENCES nodes,
            answer TEXT, basis TEXT REFERENCES nodes, version INTEGER, revision INTEGER,
            origin TEXT DEFAULT '自主', required INTEGER DEFAULT 1, priority TEXT DEFAULT '中', rationale TEXT,
            state TEXT DEFAULT '待调查', criteria TEXT, UNIQUE(source,target));
        CREATE TABLE waits(task TEXT REFERENCES board, dependency TEXT REFERENCES board, inferred INTEGER,
                           PRIMARY KEY(task,dependency));
        CREATE INDEX blocked ON waits(dependency);
        CREATE TABLE pins(task TEXT REFERENCES board, ref TEXT REFERENCES nodes, PRIMARY KEY(task,ref));
        CREATE VIEW materials AS
            SELECT *, (CASE kind WHEN 'fact' THEN 'F' ELSE 'R' END)||rowid AS short FROM nodes;
        CREATE VIEW schedule AS
            SELECT b.*, 'Q'||b.rowid AS short,
            CASE WHEN state='已核实' THEN '已回答'
                 WHEN state IN ('暂缓','放弃') THEN state
                 WHEN EXISTS (SELECT 1 FROM waits w JOIN board p ON p.id=w.dependency
                              WHERE w.task=b.id AND p.state!='已核实') THEN '等待'
                 ELSE '可办理' END AS status,
            (CASE WHEN source IS NOT NULL THEN 100 ELSE 0 END
             + CASE WHEN basis IS NOT NULL AND state!='已核实' THEN 60 ELSE 0 END
             + CASE priority WHEN '高' THEN 30 WHEN '中' THEN 15 ELSE 0 END
             + CASE WHEN id='root' THEN -10 ELSE 0 END
             + min(20, 5*(SELECT count(*) FROM waits w JOIN board c ON c.id=w.task
                          WHERE w.dependency=b.id AND c.state!='已核实' AND c.state NOT IN ('暂缓','放弃')))
            ) AS score FROM board b;
        CREATE INDEX tracked ON board(basis);
        CREATE INDEX pending ON board(id) WHERE state!='已核实';
        CREATE VIEW grounded AS
            SELECT target AS ref FROM evidence UNION SELECT ref FROM conclusions;
        CREATE VIEW confirmed AS
            SELECT ref FROM conclusions WHERE ref IN (SELECT basis FROM board WHERE state='已核实');
        -- Compare neighbors sharing a judgment without generating all O(n²) pairs.
        CREATE VIEW comparisons AS
            SELECT source, lead(source) OVER (PARTITION BY target ORDER BY source) AS peer
            FROM relations WHERE NOT stale AND evidence IS NOT NULL;
        CREATE VIEW agenda AS
            SELECT DISTINCT 0 AS priority, '核对共同依据的关联性' AS task,
                   source AS ref, peer AS target, NULL AS version
            FROM comparisons WHERE peer IS NOT NULL AND (source NOT IN paired OR peer NOT IN paired)
            UNION ALL
            SELECT 1 AS priority, '重核关系' AS task, source AS ref, target, version FROM relations WHERE stale
            UNION ALL
            SELECT 2, '检验假设', ref, NULL, version FROM nodes
                WHERE kind='reason' AND ref NOT IN grounded
            UNION ALL
            SELECT 3, '寻找关联事实', ref, NULL, version FROM nodes
                WHERE kind='fact' AND ref NOT IN paired AND ref NOT IN (SELECT source FROM evidence)
            UNION ALL
            SELECT 4, '评估事实能支持的判断', ref, NULL, version FROM nodes
                WHERE kind='fact' AND ref IN paired
                AND ref NOT IN (SELECT source FROM evidence)
            UNION ALL
            SELECT 5, '推导或质疑结论', ref, NULL, version FROM nodes
                WHERE ref IN grounded AND ref NOT IN conclusions AND ref NOT IN (SELECT source FROM support);
    """)
    db.execute("INSERT INTO board(id,question,origin,version,revision) VALUES ('root',?,'用户要求',1,1)", (task,))


def review(db, source, target, revision):
    """One durable question per contested pair, even after revision or replay."""
    texts = [db.execute("SELECT substr(text,1,80) FROM nodes WHERE ref=?", (ref,)).fetchone()[0]
             for ref in (source, target)]
    db.execute("""
        INSERT INTO board(id,parent,question,source,target,origin,version,revision)
        VALUES (?, 'root', ?, ?, ?, '质疑复核', 1, ?)
        ON CONFLICT(source,target) DO NOTHING
    """, (f"review-{revision}", f"{texts[0]} 对 {texts[1]} 的质疑是否成立？", source, target, revision))
    return db.execute("SELECT id FROM board WHERE source=? AND target=?", (source, target)).fetchone()[0]


def gaps(db):
    # The initial question may be answered by the delivery itself. A previously
    # invalidated answer or explicit verification commitment must be resolved.
    blockers = db.execute("""
        SELECT short,question,origin,state FROM schedule
        WHERE required AND state!='已核实' AND (id!='root' OR state!='待调查')
        ORDER BY source IS NULL,revision,id
    """)
    missing = []
    for row in blockers:
        next_step = "请核实后提交判断"
        if row["origin"] == "自主":
            next_step += "，或说明理由调整必要性"
        missing.append(f"{row['short']} {row['origin']} / {row['state']} · {row['question'][:80]}，{next_step}")
    return missing


ORDER = "ORDER BY status!='可办理',score DESC,required DESC,revision,id"


def token(db, ref):
    return db.execute("SELECT short FROM materials WHERE ref=?", (ref,)).fetchone()[0]


def candidates(db, value, kind=None):
    short = value.rpartition("@")[0] or value
    rows = db.execute("""SELECT *, coalesce(label,source,text) AS name FROM materials
                         WHERE (coalesce(label,source,text)=? OR short=?) AND (? IS NULL OR kind=?)""",
                      (value, short, kind, kind))
    for row in rows:
        yield Reference(row["ref"], row["name"], row["short"], row["version"], row["revision"], row["text"][:120])


def material(db, value, field, kind=None):
    for item in candidates(db, value, kind):
        if value == item.token:
            return item.key
    raise InvalidRequest("材料已修订或不存在", code="board.conflict", field=field)


def question(db, ctx, value, field):
    short = value.rpartition("@")[0] or value
    rows = db.execute("SELECT *, 'Q'||rowid AS short FROM board WHERE 'Q'||rowid=? OR question=?", (short, value))
    choices = (Reference(r["id"], r["question"], r["short"], r["version"], r["revision"], r["rationale"] or "")
               for r in rows)
    return ctx.resolve(value, choices, field=field).key


def invalidate_dependents(db, key, revision):
    db.execute("""
        WITH RECURSIVE downstream(id) AS (
            SELECT task FROM waits WHERE dependency=?
            UNION SELECT w.task FROM waits w JOIN downstream d ON w.dependency=d.id
        ) UPDATE board SET answer=NULL,state=CASE WHEN state IN ('暂缓','放弃') THEN state ELSE '重新核实' END,
            version=version+1,revision=? WHERE id IN downstream
    """, (key, revision))


def set_dependencies(db, key, dependencies, *, inferred=()):
    db.execute("DELETE FROM waits WHERE task=?", (key,))
    if len(set(dependencies)) != len(dependencies):
        raise InvalidRequest("重复的依赖", field="依赖")
    for dep in sorted(set(dependencies).union(inferred)):
        if not db.execute("SELECT 1 FROM board WHERE id=? AND state!='放弃'", (dep,)).fetchone():
            raise InvalidRequest("依赖须为已有且未放弃的问题", field="依赖")
        if db.execute("""
            WITH RECURSIVE upstream(id) AS (
                SELECT ? UNION SELECT w.dependency FROM waits w JOIN upstream u ON w.task=u.id
            ) SELECT 1 FROM upstream WHERE id=?
        """, (dep, key)).fetchone():
            raise InvalidRequest("依赖形成循环", field="依赖")
        db.execute("INSERT INTO waits VALUES (?,?,?)", (key, dep, dep not in dependencies))


def adjust(db, key, values, revision):
    row = db.execute("SELECT * FROM board WHERE id=?", (key,)).fetchone()
    status = values.get("status", "跟进")
    required = values.get("必要", row["required"])
    if row["origin"] != "自主" and not required:
        raise InvalidRequest(f"{row['origin']}须保留核实义务", field="必要", question=row["question"])
    if status == "放弃" and required:
        hint = "自主追加的方向可说明理由并将必要改为 false" if row["origin"] == "自主" else row["origin"] + "须核实"
        raise InvalidRequest(hint, field="状态", question=row["question"])
    if status == "放弃" or (row["required"] and not required):
        dependent = db.execute("SELECT short FROM schedule JOIN waits ON id=task WHERE dependency=? LIMIT 1",
                               (key,)).fetchone()
        if dependent:
            raise InvalidRequest(f"{dependent[0]} 仍依赖该方向，请先核实或调整其依赖",
                                 field="状态" if status == "放弃" else "必要", ref=dependent[0])
    if "depends_on" in values or status == "放弃":
        set_dependencies(db, key, [] if status == "放弃" else values["depends_on"])
    if "materials" in values:
        db.execute("DELETE FROM pins WHERE task=?", (key,))
        for token in values["materials"]:
            ref = material(db, token, "引用")
            db.execute("INSERT INTO pins VALUES (?,?)", (key, ref))
    if row["revision"] != revision:
        invalidate_dependents(db, key, revision)
    version = row["version"] + int(row["revision"] != revision)
    criteria = row["criteria"]
    if "条件" in values:
        criteria = json.dumps(values["条件"], ensure_ascii=False)
    state = status if status != "跟进" else "调查中"
    if status == "跟进" and values.get("初答"):
        state = "等待材料"
    db.execute("""UPDATE board SET required=?,priority=?,state=?,rationale=?,criteria=?,answer=?,version=?,revision=?
                  WHERE id=?""", (required, values["priority"], state, values["rationale"], criteria, values.get("初答"),
                                  version, revision, key))
    current = db.execute("SELECT short,state FROM schedule WHERE id=?", (key,)).fetchone()
    return {"问题": current["short"], "状态": current["state"], "必要": bool(required)}


def dependencies(db, key):
    return [dict(row) for row in db.execute("""
        SELECT 'Q'||rowid AS id,question,state,answer FROM board WHERE id IN (SELECT dependency FROM waits WHERE task=?) ORDER BY id
    """, (key,))]
