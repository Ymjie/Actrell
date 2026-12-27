"""Project the same participation rules for discovery and for transactional admission."""

from .delivery import latest_event
from ..catalog.schema import SYSTEM_ACTIONS
from ..kernel.errors import DeclarationError, InvalidRequest


class Participation:
    def __init__(self, doc, actor):
        self.doc = doc
        self.actor = actor
        self.rules = doc["definition"]["participation"]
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
        for name in list(operations):
            rule = self.policies.get(name)
            if rule:
                reason = self._denial(rule)
                if reason:
                    del operations[name]
                    self.blocked[name] = {"code": reason, "level": rule["level"]}
                    if "different_from" in rule:
                        self.blocked[name]["different_from"] = rule["different_from"]
        if not self.actor and any(rule["level"] == "local" for rule in self.rules):
            operations["@join"] = {}

    def describe(self, result):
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
            raise InvalidRequest("请核对身份级别及经办记录", field="credential", **reason)
        if action in self.policies:
            if not baseline or baseline.get("actor") != self.actor or action not in baseline["actions"]:
                raise InvalidRequest("请使用本人 credential 读取可用操作", field="view_id", code="identity.view")
            source = self.policies[action].get("different_from")
            if source and baseline.get("source", {}).get(source) != self.source.get(source):
                raise InvalidRequest("经办记录已更新，请重新核对", code="identity.view", field="view_id")
