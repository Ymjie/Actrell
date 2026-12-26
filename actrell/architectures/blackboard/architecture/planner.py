"""Maintain commitments on the board and derive optional work from the live graphs."""


def initialize(db, task):
    db.executescript("""
        CREATE TABLE board(
            id TEXT PRIMARY KEY, parent TEXT REFERENCES board, question TEXT,
            source TEXT REFERENCES nodes, target TEXT REFERENCES nodes,
            answer TEXT, basis TEXT REFERENCES nodes, version INTEGER, revision INTEGER,
            UNIQUE(source,target));
        CREATE INDEX tracked ON board(basis);
        CREATE INDEX pending ON board(id) WHERE answer IS NULL;
        CREATE VIEW grounded AS
            SELECT target AS ref FROM evidence UNION SELECT ref FROM conclusions;
        CREATE VIEW confirmed AS
            SELECT ref FROM conclusions WHERE ref IN (SELECT basis FROM board WHERE answer IS NOT NULL);
        CREATE VIEW agenda AS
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
        missing.append("主任务缺有效推导：关联事实经 link 支撑判断，判断经支持关系导出不同结论")
    if db.execute("SELECT 1 FROM board WHERE answer IS NULL LIMIT 1").fetchone():
        missing.append("黑板有待核实任务，见 pending")
    return missing
