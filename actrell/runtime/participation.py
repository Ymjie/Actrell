"""Project the same participation rules for discovery and for transactional admission."""

from .delivery import latest_event
from .tasks import CONTROLS, controls, select_task
from ..catalog.schema import SYSTEM_ACTIONS
from ..interaction import validate
from ..kernel.contracts import contract
from ..kernel.errors import DeclarationError, InvalidRequest


VERBS = {"@claim": "领取", "@release": "释放", "@transfer": "转交"}
RECIPIENT = contract({"接手者": {"type": "string", "description": "接手人的公开 actor_id"}})


def resolve(baseline, label, values):
    """Only translate targets offered by the caller's immutable menu."""
    action, task_id = baseline["routes"].get(label, (label, None))
    if task_id and action in CONTROLS:
        data = validate(RECIPIENT if action == "@transfer" else {}, values)
        values = {"task_id": task_id}
        if action == "@transfer":
            values["to"] = data["接手者"]
    return action, task_id, values


class Participation:
    def __init__(self, doc, actor):
        self.doc = doc
        self.actor = actor
        self.rules = doc["definition"]["participation"]
        self.task = None
        self.tasks = {rule["task"]: rule for rule in self.rules if "task" in rule}
        self.policies = {name: rule for rule in self.rules for name in rule["actions"]}
        self.blocked = {}
        self.source = {}

    def _denial(self, rule):
        if not self.actor or (rule["level"] == "verified" and self.actor["level"] != "verified"):
            return "identity.required"
        source = rule.get("different_from")
        if source:
            revision, event = latest_event(self.doc, source)
            other = event.get("actor", {})
            if other.get("level") != "verified":
                return "identity.source_missing"
            if other["actor_id"] == self.actor["actor_id"]:
                return "identity.same_subject"
            self.source[source] = revision
        return None

    def filter(self, operations):
        if SYSTEM_ACTIONS.intersection(operations):
            raise DeclarationError("参与者系统操作名已保留")
        self.reserved = set(operations)
        self.blocked = {}
        self.source = {}
        eligible = set()
        for name in list(operations):
            rule = self.policies.get(name)
            if rule:
                reason = self._denial(rule)
                if not reason and "task" in rule:
                    eligible.add(name)
                    if not any(row["task"] == rule["task"] and row.get("actor_id") == self.actor["actor_id"]
                               for row in self.doc["tasks"].values()):
                        reason = "claim.required"
                if reason:
                    del operations[name]
                    self.blocked[name] = {"code": reason, "level": rule["level"]}
                    if "different_from" in rule:
                        self.blocked[name]["different_from"] = rule["different_from"]
        if self.tasks:
            operations.update(controls(self.doc, self.actor, eligible, self.tasks))

    def menu(self, operations, result, *, handoff=False, offset=0, limit=20):
        """Bind display names before paging so they stay unambiguous across pages."""
        routes = {}
        rows = self.doc.get("tasks", {})
        actor = self.actor and self.actor["actor_id"]
        if not handoff and ("@release" in operations or "@transfer" in operations):
            result["handoff_ref"] = "handoff"
        for name, fields in operations.items():
            if handoff != (name in ("@release", "@transfer")):
                continue
            if name in CONTROLS:
                keys = fields["task_id"]["enum"]
            elif "task" in self.policies.get(name, {}):
                task = self.policies[name]["task"]
                keys = [key for key, row in rows.items() if row["task"] == task and row.get("actor_id") == actor]
            else:
                routes[name] = [name, None]
                continue
            for key in keys:
                row = rows[key]
                if name in CONTROLS:
                    label = VERBS[name] + row["key"]
                elif len(keys) > 1:
                    label = name + "·" + row["key"]
                else:
                    label = name
                if label != name and (label in self.reserved or label in routes or len(label) > 900):
                    base = label[:800] + "·" + row["task"][:80]
                    label = base
                    number = 1
                    while label in self.reserved or label in routes:
                        number += 1
                        label = f"{base}·{number}"
                routes[label] = [name, key]
        objects = list(dict.fromkeys(key for _, key in routes.values() if key))
        if offset + limit < len(objects):
            result.update(menu_ref="handoff" if handoff else "menu", next_offset=offset + limit)
        visible = set(objects[offset:offset + limit])
        if not handoff:
            self.describe(result, rows, actor, objects)
            for label, (name, key) in routes.items():
                if key in visible and label == name and rows[key]["key"] != rows[key]["task"]:
                    result.setdefault("targets", {})[label] = rows[key]["key"]
        return {label: route for label, route in routes.items() if not route[1] or route[1] in visible}

    def describe(self, result, rows, actor, available):
        denied = {name: item["code"] for name, item in self.blocked.items() if item["code"] != "claim.required"}
        if denied:
            result["blocked"] = dict(list(denied.items())[:5])
            if "identity.required" in denied.values():
                result["hint"] = "请由部署方为当前参与者配置受信身份。"
            elif "identity.same_subject" in denied.values():
                result["hint"] = "需要由另一位受信参与者复核。"
        waiting = [{"任务": row["key"][:100], "持有人": row.get("actor_id") or row.get("to")}
                   for key, row in rows.items() if key not in available and
                   (row.get("actor_id") or row.get("to")) not in (None, actor)]
        if waiting:
            result["waiting"] = waiting[:3]
            if not available and not denied:
                result["hint"] = "所列任务由其他参与者持有或预留，等待完成或交接。"
            if len(waiting) > 3:
                result["tasks_ref"] = "tasks"

    def authorize(self, action, baseline, maintenance):
        if maintenance:
            if not self.actor or (self.actor["level"] != "verified" and any(r["level"] == "verified" for r in self.rules)):
                raise InvalidRequest("维护需要当前架构最高身份级别", code="identity.required")
            if action in self.policies or action in SYSTEM_ACTIONS:
                raise InvalidRequest("受保护操作须从业务入口提交", code="identity.maintenance")
            return
        if action in self.blocked:
            reason = self.blocked[action]
            if reason["code"] == "claim.required":
                raise InvalidRequest("请先领取当前任务", field="action", **reason)
            raise InvalidRequest("请核对身份级别及经办记录", field="profile", **reason)
        if action in self.policies or action in CONTROLS:
            if not baseline or baseline.get("actor") != self.actor:
                raise InvalidRequest("请使用本人视图中的操作", field="view_id", code="identity.view")
            source = self.policies.get(action, {}).get("different_from")
            if source and baseline.get("source", {}).get(source) != self.source.get(source):
                raise InvalidRequest("经办记录已更新，请重新核对", code="identity.view", field="view_id")

    def select(self, action, task_id, baseline):
        rule = self.policies.get(action, {})
        if action not in CONTROLS and "task" not in rule:
            return
        self.task = select_task(self.doc, self.actor, action, rule, task_id)
        if action == "@claim":
            source = self.tasks[self.task["task"]].get("different_from")
            if source and baseline.get("source", {}).get(source) != self.source.get(source):
                raise InvalidRequest("经办记录已更新，请重新核对", code="identity.view", field="view_id")
