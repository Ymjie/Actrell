"""Project the same participation rules for discovery and for transactional admission."""

from .delivery import latest_event
from .tasks import CONTROLS, controls, select_task
from ..catalog.schema import SYSTEM_ACTIONS
from ..interaction import size
from ..kernel.errors import DeclarationError, InvalidRequest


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
        if not self.actor and any(rule["level"] == "local" for rule in self.rules):
            operations["@join"] = {}

    def describe(self, result):
        if self.tasks:
            tasks = [{**row, "actions": self.tasks[row["task"]]["actions"]}
                     for row in self.doc["tasks"].values()]
            result["tasks"] = tasks if size(tasks) <= 1800 else {"ref": "tasks", "count": len(tasks)}
        if self.source:
            result["source"] = self.source
        if self.blocked:
            result["blocked"] = self.blocked
        if not self.actor:
            result["hint"] = "本地身份可用 @join 申请，verified 请向签发方申请。read 和 act 顶层带本人 credential。"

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
                raise InvalidRequest("请先领取当前任务", field="task_id", **reason)
            raise InvalidRequest("请核对身份级别及经办记录", field="credential", **reason)
        if action in self.policies or action in CONTROLS:
            if not baseline or baseline.get("actor") != self.actor or action not in baseline["actions"]:
                raise InvalidRequest("请使用本人 credential 读取可用操作", field="view_id", code="identity.view")
            source = self.policies.get(action, {}).get("different_from")
            if source and baseline.get("source", {}).get(source) != self.source.get(source):
                raise InvalidRequest("经办记录已更新，请重新核对", code="identity.view", field="view_id")

    def select(self, action, params, task_id, baseline):
        rule = self.policies.get(action, {})
        if action in CONTROLS:
            if task_id is not None and task_id != params["task_id"]:
                raise InvalidRequest("领取操作的 task_id 填在 values 中", field="task_id")
            task_id = params["task_id"]
        elif "task" not in rule:
            if task_id is not None:
                raise InvalidRequest("当前操作无需 task_id", field="task_id")
            return
        self.task = select_task(self.doc, self.actor, action, rule, task_id, baseline)
        if action == "@claim":
            source = self.tasks[self.task["task"]].get("different_from")
            if source and baseline.get("source", {}).get(source) != self.source.get(source):
                raise InvalidRequest("经办记录已更新，请重新核对", code="identity.view", field="view_id")
