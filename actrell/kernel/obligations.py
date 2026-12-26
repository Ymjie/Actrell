"""Explicit commitments survive individual attempts and follow exact result versions."""

from .contracts import contract, parse
from .definition import FLAG, NAMES, TEXT, ensure
from .ledger import ACTIVE, record
from .values import plain

SCHEMA = {
    "name": TEXT, "reason": TEXT,
    "action": {"enum": ["create", "assign", "satisfy", "supplement", "withdraw"], "default": "create"},
    "acceptance": {**NAMES, "default": []}, "submission": {"type": "object", "default": {}},
    "works": {**NAMES, "default": [], "description": "关联的 W 编号，可追加或改派"},
    "results": {**NAMES, "default": [], "description": "满足事项的已采纳 R 编号"},
    "judgment": {"type": "object", "default": {},
                 "description": "仅按事项创建时的 submission 填写，未声明时省略。判断说明写在 reason。"},
    "review": {**FLAG, "description": "满足时要求独立判断"},
}


def validate_graph(flow):
    edges = {key: work.get("depends_on", []) for key, work in flow.works.items()}
    for name, item in flow.doc["obligations"].items():
        edges["obligation/" + name] = item["works"]
    visited = set()
    path = set()

    def visit(node):
        if node in visited:
            return
        ensure(node not in path, "depends_on",
               f"circular dependency: {node}。处理事项的工作用 assign 关联，移除等待该事项的依赖后重新安排")
        path.add(node)
        for dependency in edges.get(node, []):
            visit(dependency)
        path.remove(node)
        visited.add(node)

    for node in edges:
        visit(node)


def update(flow, data, before):
    action = data["action"]
    ensure((action == "create") == (before is None), "action", "create once, then use the current version")
    ensure(data["reason"].strip(), "reason", "describe the change")
    if before is None:
        row = {"acceptance": data["acceptance"], "submission": contract(data["submission"]),
               "review": data["review"], "status": "pending", "works": [], "results": []}
    else:
        ensure(before["status"] != "withdrawn", "name", "obligation withdrawn")
        ensure(not (data["submission"] or data["acceptance"] or data["review"]), "action", "requirements are fixed")
        row = plain(before)
    if action == "withdraw":
        ensure(data["basis"], "basis", "cite at least one result supporting withdrawal")
        row["status"] = "withdrawn"
    elif action == "satisfy":
        ensure(data["results"], "results", "cite current results")
        for ref in data["results"]:
            ensure(flow.current(ref, {}), "results", f"unknown or stale reference: {ref}", "stale_reference")
        references = set(data["results"] + data["basis"])

        def resolve(ref):
            if not flow.current(ref, {}):
                return False
            references.add(ref)
            return True

        row["results"] = data["results"]
        ensure(row["submission"] or not data["judgment"], "obligation.judgment",
               "unexpected judgment", code="obligation.judgment_not_declared",
               ref="obligation/" + data["name"], name=data["name"], version=row["version"],
               submission=row["submission"], results=data["results"], reason=data["reason"])
        row["judgment"] = parse(row["submission"], data["judgment"], prefix="obligation.judgment.", resolve=resolve)
        row["references"] = sorted(references)
        row["status"] = "satisfied"
    else:
        if data["works"] or action == "assign":
            for ref in data["works"]:
                ensure(ref in flow.works, "works", f"unknown work: {ref}")
            row["works"] = data["works"]
        row["status"] = "supplement" if action == "supplement" else "pending"
        row["results"] = []
        row.pop("judgment", None)
        row.pop("references", None)
    row.update(reason=data["reason"], basis=data["basis"], by=data["by"])
    return row


def status(flow, item):
    if item["status"] != "pending":
        return item["status"]
    works = [flow.works[key] for key in item["works"]]
    if any(work["status"] in ACTIVE for work in works):
        return "running"
    if any(work["status"] == "done" for work in works):
        return "awaiting_judgment"
    return "pending"


def unmet(flow, work):
    missing = []
    for ref in work.get("depends_on", []):
        if ref.startswith("obligation/"):
            item = flow.doc["obligations"].get(ref.split("/", 1)[1])
            ensure(item, "depends_on", f"unknown obligation: {ref}")
            ready = item["status"] == "satisfied"
        elif ref in flow.works:
            parent = flow.works[ref]
            ready = parent["status"] == "done" and any(flow.current(r, work["assignment"]) for r in parent["results"])
        else:
            ensure(ref in flow.results, "depends_on", f"unknown dependency: {ref}")
            ready = flow.current(ref, work["assignment"])
        if not ready:
            missing.append(ref)
    return missing


def refresh(flow):
    for name, row in flow.doc["obligations"].items():
        if row["status"] != "satisfied" or all(flow.current(ref, {}) for ref in row.get("references", row["results"])):
            continue
        before = plain(row)
        row.update(status="supplement", version=row["version"] + 1, reason="依据已失效", by="kernel")
        record(flow.doc, "obligation", name, before, row, row)
    for work in flow.works.values():
        if work["status"] == "ready" and unmet(flow, work):
            flow.ledger.move(work, "queued")
