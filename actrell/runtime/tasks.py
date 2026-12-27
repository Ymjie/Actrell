"""Instance-local tasks. Architecture keys determine continuity, claims determine ownership."""

from uuid import uuid4
import re

from .delivery import latest_event
from ..kernel.contracts import contract
from ..kernel.errors import InvalidRequest, DeclarationError
from ..kernel.idempotency import signature
from ..kernel.payload import check_payload
from ..kernel.values import plain

CONTROLS = ("@claim", "@release", "@transfer")


def synchronize(doc, dynamic):
    """Run only on the draft at creation and after a committed business step."""
    definition = doc["definition"]
    rules = {rule["task"]: rule for rule in definition["participation"] if "task" in rule}
    if dynamic.keys() - rules.keys():
        raise DeclarationError("tasks(ctx) 返回了未声明的任务类型")
    check_payload(dynamic, "tasks")
    phase = definition.get("flow", {}).get("states", {}).get(doc.get("phase"))
    previous = {(item["task"], item["key"]): item for item in doc.get("tasks", {}).values()}
    active = {}
    for name, rule in rules.items():
        if phase:
            available = set(phase["actions"])
            if definition["records"]:
                available.add("record")
            if phase["can_finish"]:
                available.add("finish")
            if available.isdisjoint(rule["actions"]):
                continue
        keys = dynamic.get(name, [name])
        if (not isinstance(keys, list) or any(not isinstance(k, str) or not k.strip() for k in keys)
                or len(set(keys)) != len(keys)):
            raise DeclarationError("tasks(ctx) 需要每类任务对应唯一的非空字符串数组")
        for key in keys:
            task = previous.get((name, key))
            if task is None:
                task = {"task_id": "w-" + uuid4().hex[:16], "task": name, "key": key, "version": 1}
            active[task["task_id"]] = task
    doc["tasks"] = active


def controls(doc, actor, eligible, rules):
    if not actor:
        return {}
    choices = {name: [] for name in CONTROLS}
    person = actor["actor_id"]
    for key, row in doc["tasks"].items():
        rule = rules[row["task"]]
        holder = row.get("actor_id")
        target = row.get("to")
        if not holder and target in (None, person) and eligible.intersection(rule["actions"]):
            choices["@claim"].append(key)
        if holder == person:
            choices["@transfer"].append(key)
        if not holder and not target:
            continue
        can_release = person in (holder, target, row.get("transferred_by"))
        if not can_release and "release_by" in rule:
            _, event = latest_event(doc, rule["release_by"])
            can_release = event.get("actor", {}).get("actor_id") == person
        if can_release:
            choices["@release"].append(key)
    result = {}
    for name, ids in choices.items():
        if ids:
            fields = {"task_id": {"enum": ids}}
            if name == "@transfer":
                fields["to"] = {"type": "string", "description": "接手者公开 actor_id"}
            result[name] = contract(fields)
    return result


def select_task(doc, actor, action, rule, task_id, baseline):
    tasks = doc["tasks"]
    if action in CONTROLS:
        candidates = [task_id]
    else:
        candidates = [key for key, row in tasks.items() if row["task"] == rule["task"]
                      and row.get("actor_id") == actor["actor_id"]]
    if task_id is None and len(candidates) == 1:
        task_id = candidates[0]
    if task_id not in candidates or task_id not in tasks:
        raise InvalidRequest("请指定本次办理的 task_id", field="task_id", code="task.selection", choices=candidates)
    row = tasks[task_id]
    if baseline.get("tasks", {}).get(task_id) != signature("task", row):
        raise InvalidRequest("任务或领取已变化，请核对当前持有人", field="view_id", code="claim.stale")
    return plain(row)


def change_claim(doc, actor, action, params):
    task = doc["tasks"][params["task_id"]]
    if action == "@transfer":
        target = params["to"]
        if not re.fullmatch(r"a-[0-9a-f]{32}", target) or target == actor["actor_id"]:
            raise InvalidRequest("请指定其他接手者的公开 actor_id", field="to")
    for key in ("claim_id", "actor_id", "to", "transferred_by"):
        task.pop(key, None)
    if action == "@claim":
        task.update(actor_id=actor["actor_id"], claim_id="c-" + uuid4().hex[:16])
    elif action == "@transfer":
        task.update(to=target, transferred_by=actor["actor_id"])
    task["version"] += 1
    return plain(task)
