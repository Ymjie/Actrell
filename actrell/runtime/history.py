"""Read-only analysis of committed instance snapshots, without loading user code."""

from collections import Counter, defaultdict

from .delivery import resolve_sources
from .session import Session
from .tasks import CONTROLS
from ..catalog.schema import capabilities
from ..extensions.loader import Extension
from ..interaction import validate
from ..kernel.errors import InvalidRequest, KernelError
from ..kernel.payload import check_payload
from ..kernel.storage import new_snapshot
from ..kernel.values import canonical


def usage(headers, load):
    groups = defaultdict(list)
    for row in headers:
        groups[(row["architecture"]["version"], row["definition_id"])].append(row["instance_id"])
    return [_summary(keys, load) for keys in groups.values()]


def _summary(keys, load):
    actions = Counter()
    transitions = Counter()
    revisits = Counter()
    steps = Counter()
    controls = Counter()
    sources = Counter()
    people = set()
    completed = 0
    for key in keys:
        doc = load(key)
        completed += int(doc["sealed"] is not None)
        visited = {doc["definition"].get("flow", {}).get("initial")}
        length = 0
        for revision in range(2, doc["revision"] + 1):
            event = doc["events"][str(revision)]
            if event.get("maintenance"):
                continue
            if "actor" in event:
                people.add(event["actor"]["actor_id"])
            action = event["action"]
            if action in CONTROLS and "task_id" in event:
                controls[action] += 1
                continue
            length += 1
            actions[action] += 1
            if "to" in event:
                transitions[event["from"], action, event["to"]] += 1
                if event["to"] in visited:
                    revisits[event["to"]] += 1
                visited.add(event["to"])
            for key in event.get("sources", {}):
                sources[key] += 1
        steps[str(length)] += 1
    definition = doc["definition"]
    result = {"version": doc["architecture"]["version"], "definition_id": doc["definition_id"],
              "instances": len(keys), "completed": completed, "open": len(keys) - completed,
              "steps": steps, "actions": actions, "revisits": revisits,
              "transitions": [{"from": start, "action": action, "to": end, "count": count}
                              for (start, action, end), count in transitions.items()],
              "unused": sorted(set(capabilities(definition)["operations"]) - actions.keys()),
              "sources": {key: {**definition["finish"][key]["from"], "count": count} for key, count in sources.items()}}
    if "participation" in definition:
        result.update(participants=len(people), controls=controls)
    return result


class MissingEvidence(Exception):
    """The archived facts cannot reconstruct this step."""


def _values(original, draft, event):
    action = event["action"]
    if event.get("maintenance"):
        raise MissingEvidence("维护操作需要程序试跑")
    if action == "finish":
        if original["sealed"] is None:
            raise MissingEvidence("缺少交付内容")
        return {k: v for k, v in original["sealed"].items() if k not in event.get("sources", {})}
    if action == "record":
        name = event["ref"].removeprefix("record/")
        record = original["records"].get(name)
        if not record or record["version"] != event["version"]:
            raise MissingEvidence("记录已被更新，缺少当次原值")
        return {"name": name, "value": record["value"]}
    if action in CONTROLS and "task_id" in event:
        # Map by business key. Instance-local IDs and credentials are never reused.
        prior = event.get("result", {})
        for key, row in draft.get("tasks", {}).items():
            if row["task"] == prior.get("task") and row["key"] == prior.get("key"):
                values = {"task_id": key}
                if action == "@transfer":
                    values["to"] = prior["to"]
                return values
        raise InvalidRequest("找不到对应领取任务", code="claim.missing", field="task")
    if "values" not in event:
        raise MissingEvidence("缺少操作字段")
    return event["values"]


def _step(original, draft, event, revision):
    action = event["action"]
    values = _values(original, draft, event)
    session = Session(draft, Extension(), None, check=True, actor=event.get("actor"))
    control = action in CONTROLS and "task_id" in event
    session.view(full=True, ref="handoff" if control and action != "@claim" else None,
                 limit=max(1, len(draft.get("tasks", {}))))
    label = action
    if control:
        target = [action, values["task_id"]]
        label = next((name for name, route in session.view_entry["routes"].items() if route == target), action)
        values = {"接手者": values["to"]} if action == "@transfer" else {}
    actual, params = session.prepare(label, values, baseline=session.view_entry)
    if actual != action:
        raise InvalidRequest("操作指向已变化", field="action")
    session.apply(action, params, str(revision))
    if action == "finish":
        revisions = {k: row["revision"] for k, row in resolve_sources(draft)[0].items()}
        if revisions != event.get("sources", {}) or any(
                draft["definition"]["finish"][key] != original["definition"]["finish"][key] for key in revisions):
            raise InvalidRequest("交付来源修订已变化", code="replay.sources", field="finish")
        if canonical(original["sealed"]) != canonical(draft["sealed"]):
            raise InvalidRequest("交付结果已变化", code="replay.delivery", field="finish")
    draft["events"][str(revision)] = {"action": action, "values": params, "actor": event.get("actor") or {}}
    draft["revision"] = revision
    session.sync_tasks()


def replay(original, target):
    """Evaluate compatibility only. This never re-authorizes or submits historical operations."""
    result = {"instance_id": original["id"], "revision": original["revision"], "against": target["architecture"],
              "definition_id": target["definition_id"], "completed": original["sealed"] is not None}
    if original["bundle"]["files"] or target["bundle"]["files"]:
        return {**result, "status": "insufficient", "reason": "程序架构需要隔离试跑"}
    revision, action = 1, "start"
    try:
        fields = target["definition"]["inputs"]
        inputs = validate(fields, original["inputs"]) if fields else original["inputs"]
        check_payload(inputs, "inputs")
        draft = new_snapshot(target, inputs)
        Session(draft, Extension(), None, check=True).sync_tasks()
        for revision in range(2, original["revision"] + 1):
            event = original["events"].get(str(revision))
            if not event:
                action = None
                raise MissingEvidence("缺少历史事件")
            action = event["action"]
            _step(original, draft, event, revision)
    except MissingEvidence as error:
        return {**result, "status": "insufficient", "at": revision, "action": action, "reason": str(error)}
    except KernelError as error:
        return {**result, "status": "incompatible", "at": revision, "action": action,
                "code": error.code, "field": error.field, "reason": error.message}
    return {**result, "status": "compatible"}
