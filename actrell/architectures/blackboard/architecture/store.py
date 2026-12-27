"""Transactional graph storage. A request and its effects commit together."""

import json
import sqlite3
from contextlib import closing

from actrell import InvalidRequest

from . import planner


def connect(ctx, mode="ro"):
    path = (ctx.data_dir / "blackboard.sqlite").resolve()
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(ctx):
    with closing(connect(ctx, "rwc")) as db, db:
        db.executescript("""
            CREATE TABLE nodes(ref TEXT PRIMARY KEY, kind TEXT, text TEXT, source TEXT, task TEXT REFERENCES board,
                               version INTEGER, revision INTEGER, label TEXT, status TEXT, value TEXT);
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
            CREATE VIEW paired AS SELECT source AS ref FROM pairs UNION SELECT target FROM pairs;
            CREATE VIEW evidence AS
                SELECT source,target FROM relations WHERE NOT stale AND evidence IS NOT NULL
                AND source IN paired;
            CREATE TABLE citations(source TEXT, target TEXT, revision INTEGER, PRIMARY KEY(source,target));
            CREATE VIEW direct AS
                SELECT source,target FROM relations JOIN citations USING(source,target,revision)
                WHERE NOT stale AND evidence IS NOT NULL;
            CREATE VIEW conclusions AS
                WITH RECURSIVE proof(root,ref) AS (
                    SELECT target,target FROM evidence
                    UNION
                    SELECT p.root,s.target FROM support s JOIN proof p ON s.source=p.ref
                ) SELECT ref FROM proof WHERE root<>ref UNION SELECT target FROM direct;
            CREATE TABLE joint(source TEXT, target TEXT, revision INTEGER, PRIMARY KEY(source,target));
            CREATE VIEW manual_pairs AS
                SELECT source,target FROM relations LEFT JOIN joint USING(source,target,revision)
                WHERE NOT stale AND relation IS NOT NULL AND source LIKE 'fact/%' AND joint.revision IS NULL;
            CREATE VIEW dependencies AS
                SELECT source,target FROM manual_pairs UNION SELECT target,source FROM manual_pairs
                UNION SELECT source,target FROM evidence UNION SELECT source,target FROM support
                UNION SELECT source,target FROM direct;
            CREATE TABLE stages(revision INTEGER PRIMARY KEY, stale INTEGER DEFAULT 0);
            CREATE TABLE stage_materials(stage INTEGER REFERENCES stages, ref TEXT REFERENCES nodes, version INTEGER);
            CREATE TABLE stage_questions(stage INTEGER REFERENCES stages, task TEXT REFERENCES board, version INTEGER);
            CREATE TABLE edits(request TEXT PRIMARY KEY, revision INTEGER UNIQUE, action TEXT,
                               payload TEXT, result TEXT);
        """)
        planner.initialize(db, ctx.inputs["task"])


def reopen(db, revision, source, target=None):
    # Compute the dependency closure before a node edit makes its outgoing edges stale.
    db.execute("""
        WITH RECURSIVE affected(ref) AS (
            SELECT ? UNION SELECT ?
            UNION SELECT d.target FROM dependencies d JOIN affected a ON d.source=a.ref
        ), impacted(id) AS (
            SELECT id FROM board WHERE state='已核实'
                AND (basis IN affected OR source IN affected OR target IN affected)
            UNION SELECT task FROM pins WHERE ref IN affected
            UNION SELECT w.task FROM waits w JOIN impacted i ON w.dependency=i.id
        ) UPDATE board SET answer=NULL,state=CASE WHEN state IN ('暂缓','放弃') THEN state ELSE '重新核实' END,
            version=version+1,revision=? WHERE id IN impacted
    """, (source, target, revision))
    return db.execute("SELECT changes()").fetchone()[0]


def check_version(row, values, ref):
    current = row["version"] if row else None
    if current != values.get("version"):
        raise InvalidRequest("对象版本冲突", code="board.conflict", field="version",
                             current=current, ref=ref)
    return (current or 0) + 1


def node(db, kind, values, revision):
    ref = kind + "/" + values["id"]
    old = db.execute("SELECT version,task FROM nodes WHERE ref=?", (ref,)).fetchone()
    version = check_version(old, values, ref)
    task = values.get("task", old["task"] if old else "root")
    if not db.execute("SELECT 1 FROM board WHERE id=?", (task,)).fetchone():
        raise InvalidRequest("所属问题不存在", field="task")
    reopened = reopen(db, revision, ref) if old else 0
    db.execute("""
        INSERT INTO nodes VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(ref) DO UPDATE SET
        text=excluded.text,source=excluded.source,task=excluded.task,version=excluded.version,
        revision=excluded.revision,label=coalesce(excluded.label,nodes.label),
        status=excluded.status,value=excluded.value
    """, (ref, kind, values["text"], values.get("source"), task, version, revision, values.get("label"),
          values.get("状态", "已核实" if kind == "fact" else None), json.dumps(values.get("值"), ensure_ascii=False)))
    return {"ref": ref, "version": version, "reopened": reopened}


def edge(db, action, values, revision, *, new_pair=False):
    source, target = values["source"], values["target"]
    if source == target:
        raise InvalidRequest("两个端点须不同", field="target")
    for field in ("source", "target"):
        if not db.execute("SELECT 1 FROM nodes WHERE ref=?", (values[field],)).fetchone():
            raise InvalidRequest("关系端点不存在", field=field, code="board.reference")
    origin, destination = source.partition("/")[0], target.partition("/")[0]
    if action == "link":
        if (origin, destination) != ("fact", "reason"):
            raise InvalidRequest("证据关系由事实指向判断", field="source" if origin != "fact" else "target")
    elif origin != destination:
        raise InvalidRequest("同图关系的端点类型不一致", field="target")
    elif origin == "reason" and values["relation"] not in ("支持", "质疑"):
        raise InvalidRequest("判断间的关系只能是支持或质疑", field="relation", expected=["支持", "质疑"])
    old = db.execute("SELECT version FROM edges WHERE source=? AND target=?", (source, target)).fetchone()
    version = check_version(old, values, source)
    if new_pair:
        reopened = 0
    elif origin == destination == "fact" or values.get("relation") == "质疑":
        reopened = reopen(db, revision, source, target)
    else:
        reopened = reopen(db, revision, target)
    db.execute("""
        INSERT INTO edges VALUES (?,?,?,?,?,?) ON CONFLICT(source,target) DO UPDATE SET
        relation=excluded.relation,evidence=excluded.evidence,version=excluded.version,revision=excluded.revision
    """, (source, target, values.get("relation"), values.get("evidence"), version, revision))
    if new_pair:
        db.execute("INSERT OR REPLACE INTO joint VALUES (?,?,?)", (source, target, revision))
    result = {"source": source, "target": target, "version": version, "reopened": reopened}
    if origin == "reason" and values.get("relation") == "质疑":
        result["review"] = planner.review(db, source, target, revision)
    return result


def verify(db, criteria, basis, field):
    facts = db.execute("""
        WITH RECURSIVE used(ref) AS (
            SELECT ? UNION SELECT s.source FROM support s JOIN used u ON s.target=u.ref
        ) SELECT DISTINCT n.* FROM nodes n JOIN relations r ON n.ref=r.source
          WHERE r.target IN used AND NOT r.stale AND r.evidence IS NOT NULL
    """, (basis,)).fetchall()
    pending = [row["label"] or row["source"] for row in facts if row["status"] != "已核实"]
    if not facts or pending:
        raise InvalidRequest("正式判断的依据仍待核实或已失效", field=field, pending=pending)
    if not criteria:
        return
    rule = json.loads(criteria)
    types = {"整数": (int,), "数值": (int, float), "布尔": (bool,), "文本": (str,)}
    matches = [row for row in facts if "来源" not in rule or rule["来源"] == row["source"]]
    if not matches:
        raise InvalidRequest("所采用的来源与核实条件指定的来源名称不同", field=field, criteria=rule,
                             sources=[r["source"] for r in facts])
    if "类型" in rule:
        for row in matches:
            value = json.loads(row["value"])
            if value is None and rule["类型"] == "文本":
                value = row["text"]
            if type(value) in types[rule["类型"]]:
                return
        raise InvalidRequest("对应来源缺少符合类型的值", field=field, criteria=rule,
                             actual=[json.loads(r["value"]) for r in matches])


def note(db, action, values, revision, *, field="basis"):
    key = values["id"]
    ref = "note/" + key
    old = db.execute("SELECT version,parent,status,criteria FROM schedule WHERE id=?", (key,)).fetchone()
    version = check_version(old, values, ref)
    if action == "post":
        if key == "root" or key.startswith("review-"):
            raise InvalidRequest("主问题和复核问题的标识已保留", field="id")
        parent = values.get("parent", old["parent"] if old else "root")
        if old and parent != old["parent"]:
            raise InvalidRequest("已有任务保留原父任务", field="parent", current=old["parent"])
        if not db.execute("SELECT 1 FROM board WHERE id=?", (parent,)).fetchone():
            raise InvalidRequest("上级问题不存在", field="parent")
        if old:
            planner.invalidate_dependents(db, key, revision)
        db.execute("""
            INSERT INTO board(id,parent,question,version,revision,required) VALUES (?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET question=excluded.question,answer=NULL,basis=NULL,
                version=excluded.version,revision=excluded.revision,state='待调查'
        """, (key, parent, values["question"], version, revision, values.get("required", True)))
        return {"ref": ref, "version": version}
    if not old or old["status"] not in ("可办理", "已回答"):
        raise InvalidRequest("方向未激活或依赖未满足", field="id")
    basis = values["basis"]
    if key == "root" and not db.execute("SELECT 1 FROM conclusions WHERE ref=?", (basis,)).fetchone():
        raise InvalidRequest("主问题需要有直接依据或完整推导的结论", field="basis")
    if not db.execute("SELECT 1 FROM grounded WHERE ref=?", (basis,)).fetchone():
        raise InvalidRequest("判断缺少当前依据", field="basis")
    verify(db, old["criteria"], basis, field)
    planner.invalidate_dependents(db, key, revision)
    db.execute("UPDATE board SET answer=?,basis=?,state='已核实',version=?,revision=? WHERE id=?",
               (values["answer"], basis, version, revision, key))
    return {"ref": ref, "version": version}


def answer(db, task, values, revision, suffix="", field="materials"):
    facts, judgments = [], []
    for token in values["materials"]:
        ref = planner.material(db, token, "materials")
        if ref.startswith("fact/"):
            facts.append(ref)
        else:
            judgments.append(ref)
    if len(set(facts + judgments)) != len(facts + judgments):
        raise InvalidRequest("同一依据不能重复计算", field=field)
    direct = values["kind"] == "直接"
    if (direct and (len(facts) != 1 or judgments)) or (not direct and len(facts) < 2):
        raise InvalidRequest("直接回答仅依据一条原始记录，推导至少需要两项相关事实", field=field)
    if judgments:
        dependencies = {r[0] for r in db.execute("SELECT dependency FROM waits WHERE task=?", (task,))}
        for ref in judgments:
            owner = db.execute("""SELECT id FROM board WHERE basis=? AND state='已核实'
                                  AND id!=? AND basis IN confirmed ORDER BY id LIMIT 1""", (ref, task)).fetchone()
            if not owner:
                raise InvalidRequest("附加判断须为另一问题当前已核实的结论", field=field, ref=planner.token(db, ref))
            dependencies.add(owner[0])
        planner.set_dependencies(db, task, sorted(dependencies))
    conclusion = node(db, "reason", {"id": f"answer-{revision}{suffix}", "text": values["answer"], "task": task}, revision)
    target = conclusion["ref"]
    explanation = values["explanation"]
    if direct:
        edge(db, "link", {"source": facts[0], "target": target, "evidence": explanation}, revision)
        db.execute("INSERT INTO citations VALUES (?,?,?)", (facts[0], target, revision))
    else:
        # Only the expressly selected records jointly support this inference.
        for peer in facts[1:]:
            pair = db.execute("SELECT version,stale FROM relations WHERE source=? AND target=?",
                              (facts[0], peer)).fetchone()
            if pair and not pair["stale"]:
                continue
            relation = {"source": facts[0], "target": peer, "relation": explanation}
            if pair:
                relation["version"] = pair["version"]
            edge(db, "relate", relation, revision, new_pair=True)
        step = node(db, "reason", {"id": f"step-{revision}{suffix}", "text": explanation, "task": task}, revision)
        for fact in facts:
            edge(db, "link", {"source": fact, "target": step["ref"], "evidence": explanation}, revision)
        for judgment in judgments:
            edge(db, "relate", {"source": judgment, "target": step["ref"], "relation": "支持"}, revision)
        edge(db, "relate", {"source": step["ref"], "target": target, "relation": "支持"}, revision)
    version = db.execute("SELECT version FROM board WHERE id=?", (task,)).fetchone()[0]
    result = note(db, "resolve", {"id": task, "answer": values["answer"], "basis": target,
                                  "version": version}, revision, field=field)
    return {**result, "basis": target, "judgment": planner.token(db, target)}
