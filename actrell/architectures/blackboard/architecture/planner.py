"""Maintain commitments on the board and derive optional work from the live graphs."""

from actrell import InvalidRequest


def initialize(db, task):
    db.executescript("""
        CREATE TABLE board(
            id TEXT PRIMARY KEY, parent TEXT REFERENCES board, question TEXT,
            source TEXT REFERENCES nodes, target TEXT REFERENCES nodes,
            answer TEXT, basis TEXT REFERENCES nodes, version INTEGER, revision INTEGER,
            required INTEGER DEFAULT 1, priority TEXT DEFAULT '中', rationale TEXT,
            disposition TEXT DEFAULT '跟进', UNIQUE(source,target));
        CREATE TABLE waits(task TEXT REFERENCES board, dependency TEXT REFERENCES board,
                           PRIMARY KEY(task,dependency));
        CREATE INDEX blocked ON waits(dependency);
        CREATE TABLE pins(task TEXT REFERENCES board, ref TEXT REFERENCES nodes, PRIMARY KEY(task,ref));
        CREATE VIEW schedule AS
            SELECT b.*,
            CASE WHEN answer IS NOT NULL THEN '已回答'
                 WHEN disposition!='跟进' THEN disposition
                 WHEN EXISTS (SELECT 1 FROM waits w JOIN board p ON p.id=w.dependency
                              WHERE w.task=b.id AND p.answer IS NULL) THEN '等待'
                 ELSE '可办理' END AS status,
            (CASE WHEN source IS NOT NULL THEN 100 ELSE 0 END
             + CASE WHEN basis IS NOT NULL AND answer IS NULL THEN 60 ELSE 0 END
             + CASE priority WHEN '高' THEN 30 WHEN '中' THEN 15 ELSE 0 END
             + CASE WHEN id='root' THEN -10 ELSE 0 END
             + min(20, 5*(SELECT count(*) FROM waits w JOIN board c ON c.id=w.task
                          WHERE w.dependency=b.id AND c.answer IS NULL AND c.disposition='跟进'))
            ) AS score FROM board b;
        CREATE INDEX tracked ON board(basis);
        CREATE INDEX pending ON board(id) WHERE answer IS NULL;
        CREATE VIEW grounded AS
            SELECT target AS ref FROM evidence UNION SELECT ref FROM conclusions;
        CREATE VIEW confirmed AS
            SELECT ref FROM conclusions WHERE ref IN (SELECT basis FROM board WHERE answer IS NOT NULL);
        -- Compare neighbors sharing a judgment without generating all O(n²) pairs.
        CREATE VIEW comparisons AS
            SELECT source, lead(source) OVER (PARTITION BY target ORDER BY source) AS peer
            FROM relations WHERE NOT stale AND evidence IS NOT NULL;
        CREATE VIEW agenda AS
            SELECT DISTINCT 0 AS priority, '核对共同依据，若有关联用 relate' AS task,
                   source AS ref, peer AS target, NULL AS version
            FROM comparisons WHERE peer IS NOT NULL AND (source NOT IN paired OR peer NOT IN paired)
            UNION ALL
            SELECT 1 AS priority, '重核关系' AS task, source AS ref, target, version FROM relations WHERE stale
            UNION ALL
            SELECT 2, '检验假设', ref, NULL, version FROM nodes
                WHERE kind='reason' AND ref NOT IN grounded
            UNION ALL
            SELECT 3, '寻找关联事实', ref, NULL, version FROM nodes
                WHERE kind='fact' AND ref NOT IN paired
            UNION ALL
            SELECT 4, '评估事实能支持的判断', ref, NULL, version FROM nodes
                WHERE kind='fact' AND ref IN paired
                AND ref NOT IN (SELECT source FROM evidence)
            UNION ALL
            SELECT 5, '推导或质疑结论', ref, NULL, version FROM nodes
                WHERE ref IN grounded AND ref NOT IN conclusions AND ref NOT IN (SELECT source FROM support);
    """)
    db.execute("INSERT INTO board(id,question,version,revision) VALUES ('root',?,1,1)", (task,))


def review(db, source, target, revision):
    """One durable question per contested pair, even after revision or replay."""
    db.execute("""
        INSERT INTO board(id,parent,question,source,target,version,revision)
        VALUES (?, 'root', ?, ?, ?, 1, ?)
        ON CONFLICT(source,target) DO NOTHING
    """, (f"review-{revision}", f"{source} 对 {target} 的质疑是否成立？", source, target, revision))
    return db.execute("SELECT id FROM board WHERE source=? AND target=?", (source, target)).fetchone()[0]


def gaps(db):
    missing = []
    if not db.execute("SELECT 1 FROM conclusions LIMIT 1").fetchone():
        if not db.execute("SELECT 1 FROM nodes WHERE kind='fact' LIMIT 1").fetchone():
            return ["请记录有出处的发现，或先探索问题和假设"]
        missing.append("用回答/root 核实原始记录明示的答案或提交多项相关材料进行推导。")
        if db.execute("SELECT 1 FROM edges LIMIT 1").fetchone():
            if not db.execute("SELECT 1 FROM pairs LIMIT 1").fetchone():
                missing.append("手动推导可用 relate 连接相关事实")
            elif not db.execute("SELECT 1 FROM evidence LIMIT 1").fetchone():
                missing.append("手动推导需说明事实如何支持判断")
            else:
                missing.append("核对依据指向的判断能否沿支持关系导出不同结论")
    if db.execute("SELECT 1 FROM board WHERE required AND answer IS NULL LIMIT 1").fetchone():
        missing.append("黑板有待核实任务，见 pending")
    return missing


ORDER = "ORDER BY status!='可办理',score DESC,required DESC,revision,id"


def material(db, token, field, kind=None):
    ref, _, version = token.rpartition("@")
    row = db.execute("SELECT kind,version FROM nodes WHERE ref=?", (ref,)).fetchone()
    if not row or (kind and row["kind"] != kind):
        raise InvalidRequest("从材料清单复制带 @版本 的引用", field=field)
    if version != str(row["version"]):
        raise InvalidRequest("材料已修订，重新核实", code="board.conflict", ref=ref, current=row["version"])
    return ref


def invalidate_dependents(db, key, revision):
    db.execute("""
        WITH RECURSIVE downstream(id) AS (
            SELECT task FROM waits WHERE dependency=?
            UNION SELECT w.task FROM waits w JOIN downstream d ON w.dependency=d.id
        ) UPDATE board SET answer=NULL,version=version+1,revision=? WHERE id IN downstream
    """, (key, revision))


def set_dependencies(db, key, dependencies):
    db.execute("DELETE FROM waits WHERE task=?", (key,))
    for dep in dependencies:
        if not db.execute("SELECT 1 FROM board WHERE id=? AND disposition!='放弃'", (dep,)).fetchone():
            raise InvalidRequest("依赖须为已有且未放弃的问题", field="depends_on")
        if db.execute("""
            WITH RECURSIVE upstream(id) AS (
                SELECT ? UNION SELECT w.dependency FROM waits w JOIN upstream u ON w.task=u.id
            ) SELECT 1 FROM upstream WHERE id=?
        """, (dep, key)).fetchone():
            raise InvalidRequest("依赖形成循环", field="depends_on")
        db.execute("INSERT INTO waits VALUES (?,?)", (key, dep))


def adjust(db, key, values, revision):
    row = db.execute("SELECT * FROM board WHERE id=?", (key,)).fetchone()
    status = values.get("status", "跟进")
    if status == "放弃" and (row["required"] or db.execute(
            "SELECT 1 FROM waits WHERE dependency=?", (key,)).fetchone()):
        raise InvalidRequest("必要问题和其他分支依赖的方向需要核实", field="status")
    if "depends_on" in values or status == "放弃":
        set_dependencies(db, key, [] if status == "放弃" else values["depends_on"])
    if "materials" in values:
        db.execute("DELETE FROM pins WHERE task=?", (key,))
        for token in values["materials"]:
            ref = material(db, token, "materials")
            db.execute("INSERT INTO pins VALUES (?,?)", (key, ref))
    if row["revision"] != revision:
        invalidate_dependents(db, key, revision)
    version = row["version"] + int(row["revision"] != revision)
    db.execute("""UPDATE board SET priority=?,disposition=?,rationale=?,answer=NULL,version=?,revision=?
                  WHERE id=?""", (values["priority"], status, values["rationale"], version, revision, key))
    current = db.execute("SELECT status FROM schedule WHERE id=?", (key,)).fetchone()
    return {"id": key, "version": version, "status": current[0]}


def dependencies(db, key):
    return [dict(row) for row in db.execute("""
        SELECT id,version,answer FROM board WHERE id IN (SELECT dependency FROM waits WHERE task=?) ORDER BY id
    """, (key,))]
