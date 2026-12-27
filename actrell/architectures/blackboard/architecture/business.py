"""Apply one business submission in one board transaction."""

import json
from contextlib import closing

from actrell import InvalidRequest

from . import planner
from .store import answer, connect, edge, node, note


def discovery(db, ctx, revision):
    action, values = ctx.action, ctx.values
    is_fact = action == "记录发现"
    kind = "fact" if is_fact else "reason"
    fields = {"id": f"entry-{revision}", "text": values["text"]}
    if "task" in values:
        fields["task"] = planner.question(db, ctx, values["task"], "task")
    if is_fact:
        fields.update(source=values["source"], label=values.get("名称"), 状态=values["状态"], 值=values.get("值"))
    if "replace" in values:
        name = values["replace"]
        item = ctx.resolve(name, planner.candidates(db, name, kind), field="replace")
        fields.update(id=item.key.split("/")[1], version=item.version)
    result = node(db, kind, fields, revision)
    result["material"] = planner.token(db, result["ref"])
    if "challenge" in values:
        name = values["challenge"]
        target = ctx.resolve(name, planner.candidates(db, name, "reason"), field="challenge").key
        link = {"source": result["ref"], "target": target, "relation": "质疑"}
        old = db.execute("SELECT version FROM edges WHERE source=? AND target=?", (result["ref"], target)).fetchone()
        if old:
            link["version"] = old["version"]
        result.update(edge(db, "relate", link, revision))
    return {key: result[key] for key in ("material", "review", "reopened") if key in result}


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
        if task["state"] != "已核实":
            pending.append(task["question"])
    return {**row, "引用": tokens, "待核实": pending}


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


def progress(db, ctx, revision):
    values = ctx.values
    if not values:
        raise InvalidRequest("缺少业务进展")
    attached = []
    for i, row in enumerate(values.get("发现", [])):
        data = {**row, "id": f"entry-{revision}-{i}", "text": row["内容"], "source": row["来源"], "label": row.get("名称")}
        if "修订" in row:
            name = row["修订"]
            item = ctx.resolve(name, planner.candidates(db, name, "fact"), field=f"发现[{i}].修订")
            if item.revision == revision:
                raise InvalidRequest("同一次调查中有重复修订", field=f"发现[{i}].修订")
            data.update(id=item.key.split("/")[1], version=item.version)
        result = node(db, "fact", data, revision)
        attached.append(planner.token(db, result["ref"]))

    directions = values.get("后续问题", [])
    for i, row in enumerate(directions):
        note(db, "post", {"id": f"branch-{revision}-{i}", "question": row["问题"], "required": row["必要"]}, revision)
    for i, row in enumerate(directions):
        path = f"后续问题[{i}]"
        deps = [planner.question(db, ctx, name, path + ".依赖") for name in row.get("依赖", [])]
        refs = selected(db, ctx, row.get("引用", []), path + ".引用")
        planner.adjust(db, f"branch-{revision}-{i}", {**row, "priority": row["优先级"], "rationale": row["理由"], "status": row["状态"],
                       "depends_on": deps, "materials": refs}, revision)

    judgments = [(f"其他判断[{i}]", row) for i, row in enumerate(values.get("其他判断", []))]
    if "判断" in values:
        judgments.append(("判断", values["判断"]))
    verified = []
    for i, (path, row) in enumerate(judgments):
        question = row.get("问题", "root")
        task = planner.question(db, ctx, question, path + ".问题")
        if path != "判断" and task == "root":
            # A supporting assessment has its own evidence and lifetime.
            task = f"assessment-{revision}-{i}"
            note(db, "post", {"id": task, "question": row["结论"], "required": False}, revision)
        refs = selected(db, ctx, row.get("引用", attached), path + ".引用")
        kind = row.get("类型", "直接" if len(refs) == 1 else "推导")
        data = {"answer": row["结论"], "explanation": row["依据"], "materials": refs, "kind": kind}
        result = answer(db, task, data, revision, f"-{i}", field=path + ".引用")
        verified.append(result["judgment"])
    result = {"发现": attached, "判断": verified, "后续问题": [row["问题"] for row in directions]}
    if "阶段成果" in values:
        result["stage"] = stage(db, ctx, values["阶段成果"], attached, revision)
    return result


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
    if action in ("记录发现", "提出假设"):
        return discovery(db, ctx, revision)
    if action == "开辟方向" or action.startswith(("调整/", "回答/")):
        if "materials" in values:
            values["materials"] = selected(db, ctx, values["materials"], "materials")
        if "depends_on" in values:
            values["depends_on"] = [planner.question(db, ctx, name, "depends_on") for name in values["depends_on"]]
        if "parent" in values:
            values["parent"] = planner.question(db, ctx, values["parent"], "parent")
    if action == "开辟方向":
        key = f"branch-{revision}"
        note(db, "post", dict(values, id=key), revision)
        return planner.adjust(db, key, values, revision)
    if action.startswith("调整/"):
        return planner.adjust(db, action.split("/", 1)[1], values, revision)
    if action.startswith("回答/"):
        result = answer(db, action.split("/", 1)[1], values, revision)
        return {"judgment": result["judgment"]}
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
