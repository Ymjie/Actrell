"""Apply one business submission in one board transaction."""

import json
from contextlib import closing

from actrell import InvalidRequest

from . import planner
from .store import answer, connect, edge, node, note


def hypothesis(db, ctx, row, revision):
    fields = {"id": f"hypothesis-{revision}", "text": row["内容"]}
    if "问题" in row:
        fields["task"] = planner.question(db, ctx, row["问题"], "假设.问题")
    if "修订" in row:
        name = row["修订"]
        item = ctx.resolve(name, planner.candidates(db, name, "reason"), field="假设.修订")
        fields.update(id=item.key.split("/")[1], version=item.version)
    result = node(db, "reason", fields, revision)
    output = {"假设": planner.token(db, result["ref"])}
    if "质疑" in row:
        name = row["质疑"]
        target = ctx.resolve(name, planner.candidates(db, name, "reason"), field="假设.质疑").key
        link = {"source": result["ref"], "target": target, "relation": "质疑"}
        old = db.execute("SELECT version FROM edges WHERE source=? AND target=?", (result["ref"], target)).fetchone()
        if old:
            link["version"] = old["version"]
        review = edge(db, "relate", link, revision)["review"]
        output["复核"] = db.execute("SELECT short FROM schedule WHERE id=?", (review,)).fetchone()[0]
    return output


def selected(db, ctx, names, field):
    items = [ctx.resolve(name, planner.candidates(db, name), field=f"{field}[{i}]").token
             for i, name in enumerate(names)]
    if len(set(items)) != len(items):
        raise InvalidRequest("同一材料只能引用一次", field=field)
    return items


def stage(db, ctx, row, attached, revision):
    tokens = selected(db, ctx, row.get("引用", attached), "阶段成果.引用")
    db.execute("INSERT INTO stages(revision) VALUES (?)", (revision,))
    for token in tokens:
        ref = planner.material(db, token, "阶段成果.引用")
        db.execute("INSERT INTO stage_materials SELECT ?,ref,version FROM nodes WHERE ref=?", (revision, ref))
        db.execute("INSERT INTO stage_questions SELECT ?,id,version FROM board WHERE NOT required AND basis=?",
                   (revision, ref))
    pending = []
    for task in db.execute("SELECT * FROM schedule WHERE required " + planner.ORDER):
        if task["revision"] != revision and task["revision"] > ctx.observed_revision:
            raise InvalidRequest("必要问题已变化", code="reference.stale", current=task["question"])
        db.execute("INSERT INTO stage_questions VALUES (?,?,?)", (revision, task["id"], task["version"]))
        if task["state"] != "已核实" and (task["id"] != "root" or task["state"] != "待调查"):
            pending.append(task["question"])
    return {**row, "引用": [t.partition("@")[0] for t in tokens], "待核实": pending}


def reassess(db):
    db.execute("""
        UPDATE stages SET stale=1 WHERE NOT stale AND (
            EXISTS (SELECT 1 FROM stage_materials m JOIN nodes n ON n.ref=m.ref
                    WHERE m.stage=stages.revision AND m.version!=n.version)
            OR EXISTS (SELECT 1 FROM stage_questions q JOIN board b ON b.id=q.task
                       WHERE q.stage=stages.revision AND q.version!=b.version)
            OR EXISTS (SELECT 1 FROM board b WHERE b.required AND NOT EXISTS (
                SELECT 1 FROM stage_questions q WHERE q.stage=stages.revision AND q.task=b.id))
        )
    """)


def plan(db, ctx, key, row, revision):
    values = {**row, "priority": row["优先级"], "rationale": row["理由"], "status": row["状态"]}
    if "依赖" in row:
        values["depends_on"] = [planner.question(db, ctx, name, "依赖") for name in row["依赖"]]
    if "引用" in row:
        values["materials"] = selected(db, ctx, row["引用"], "引用")
    return planner.adjust(db, key, values, revision)


def progress(db, ctx, revision):
    values = ctx.values
    if not values:
        raise InvalidRequest("缺少业务进展")
    output = {}
    directions = values.get("后续问题", [])
    for i, row in enumerate(directions):
        data = {"id": f"branch-{revision}-{i}", "question": row["问题"], "origin": row["来源"],
                "required": row["来源"] == "用户要求" or row.get("必要", False)}
        if "上级" in row:
            data["parent"] = planner.question(db, ctx, row["上级"], f"后续问题[{i}].上级")
        note(db, "post", data, revision)
    attached = []
    for i, row in enumerate(values.get("发现", [])):
        data = {**row, "id": f"entry-{revision}-{i}", "text": row["内容"], "source": row["来源"], "label": row.get("名称")}
        if "问题" in row:
            data["task"] = planner.question(db, ctx, row["问题"], f"发现[{i}].问题")
        if "修订" in row:
            name = row["修订"]
            item = ctx.resolve(name, planner.candidates(db, name, "fact"), field=f"发现[{i}].修订")
            if item.revision == revision:
                raise InvalidRequest("同一次调查中有重复修订", field=f"发现[{i}].修订")
            data.update(id=item.key.split("/")[1], version=item.version)
        result = node(db, "fact", data, revision)
        attached.append(planner.token(db, result["ref"]))

    if attached:
        output["发现"] = attached
    if "假设" in values:
        output.update(hypothesis(db, ctx, values["假设"], revision))
    if directions:
        output["后续问题"] = [plan(db, ctx, f"branch-{revision}-{i}", row, revision)["问题"]
                           for i, row in enumerate(directions)]

    judgments = values.get("判断", [])
    rows = [judgments] if isinstance(judgments, dict) else judgments
    targets = []
    latest = {}
    for i, row in enumerate(rows):
        path = "判断" if isinstance(judgments, dict) else f"判断[{i}]"
        task = planner.question(db, ctx, row.get("问题", "Q1"), path + ".问题")
        targets.append((task, path, row))
        latest[task] = i
    verified = []
    for i, (task, path, row) in enumerate(targets):
        if latest[task] != i:
            # A supporting assessment has its own evidence and lifetime.
            task = f"assessment-{revision}-{i}"
            note(db, "post", {"id": task, "question": row["结论"], "required": False}, revision)
        refs = selected(db, ctx, row.get("引用", attached), path + ".引用")
        kind = row["类型"]
        data = {"answer": row["结论"], "explanation": row["依据"], "materials": refs, "kind": kind}
        result = answer(db, task, data, revision, f"-{i}", field=path + ".引用")
        verified.append(result["judgment"])
    if verified:
        output["判断"] = verified
    if "阶段成果" in values:
        output["stage"] = stage(db, ctx, values["阶段成果"], attached, revision)
    return output


def check_content(values, prefix=""):
    for key, value in values.items():
        path = prefix + key
        if isinstance(value, str) and not value.strip():
            raise InvalidRequest("内容为空", field=path)
        if isinstance(value, dict):
            check_content(value, path + ".")
        if isinstance(value, list):
            for i, row in enumerate(value):
                if isinstance(row, dict):
                    check_content(row, f"{path}[{i}].")


def update(db, ctx, revision):
    action, values = ctx.action, ctx.values
    check_content(values)
    if action == "提交进展":
        return progress(db, ctx, revision)
    key = values.get("id", "")
    if "/" in key or key.strip() != key:
        raise InvalidRequest("标识含有斜杠或首尾空格", field="id")
    if action == "调整方向":
        task = planner.question(db, ctx, values["问题"], "问题")
        return plan(db, ctx, task, values, revision)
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
        result = update(db, ctx, revision)
        reassess(db)
        db.execute("INSERT INTO edits VALUES (?,?,?,?,?)", (ctx.request_id, revision, ctx.action,
                   json.dumps(ctx.values, ensure_ascii=False), json.dumps(result, ensure_ascii=False)))
        return result
