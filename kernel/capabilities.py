"""Explicit composition of actions, operations and per-draft lifecycle hooks."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from .errors import InvalidRequest, PermissionDenied
from .schema import Access, ActionSpec, Field


@dataclass(frozen=True, slots=True)
class OperationSpec:
    handler: Callable
    access: Access = Access()


@dataclass(frozen=True, slots=True)
class Capability:
    name: str
    actions: Mapping[str, ActionSpec] = field(default_factory=dict)
    operations: Mapping[str, OperationSpec] = field(default_factory=dict)
    grants: Mapping[str, Access] = field(default_factory=dict)
    initial: Callable | None = None
    verify: Callable | None = None
    guard: Callable | None = None
    project: Callable | None = None
    preview: Callable | None = None
    queries: Mapping[str, Callable] = field(default_factory=dict)


class Registry:
    def __init__(self, *plugins: Capability, namespace: str = ""):
        self.namespace = namespace
        actions, rules, installed = {}, {}, {}
        for plugin in plugins:
            if plugin.name in installed:
                raise ValueError(f"duplicate capability: {plugin.name}")
            installed[plugin.name] = plugin
            for group in (plugin.actions, plugin.operations, plugin.grants):
                if duplicate := rules.keys() & group.keys():
                    raise ValueError(f"duplicate declarations: {sorted(duplicate)}")
                for name, spec in group.items():
                    rules[name] = spec if isinstance(spec, Access) else spec.access
            actions.update(plugin.actions)
        self.plugins = MappingProxyType(installed)
        self.actions = MappingProxyType(actions)
        self.rules = MappingProxyType(rules)
        self.permissions = frozenset(key for key, rule in rules.items()
                                     if not rule.internal and (key not in actions or actions[key].mode in ('write', 'proposal')))

    def initial(self, context):
        return {name: plugin.initial(context) if plugin.initial else {} for name, plugin in self.plugins.items()}

    def verify(self, work):
        for plugin in self.plugins.values():
            if plugin.verify:
                plugin.verify(work)

    def rule(self, name):
        return self.rules.get(name, Access())

    def extension_name(self, name):
        return f"{self.namespace}:{name}" if self.namespace else name

    def disabled_fields(self, uses, action):
        spec = self.actions.get(action)
        if spec:
            for key, param in spec.fields.items():
                if param.use and param.use not in uses:
                    yield key, param.use

    def validate_uses(self, work, action, params):
        require_capability(work, action, self.rule(action).use)
        for key, capability in self.disabled_fields(work.uses, action):
            rows = params["rows"] if self.actions[action].batch else (params,)
            if any(row[key] for row in rows):
                require_capability(work, action, capability)

    def contract(self, model, action):
        spec = self.actions.get(action)
        if spec and spec.mode != "create":
            return spec
        prefix = self.extension_name("")
        declaration = model.actions.get(action.removeprefix(prefix)) if action.startswith(prefix) else None
        if not declaration:
            raise InvalidRequest(f"unknown action: {action}", action=action, field="action")
        fields = {}
        for name, options in declaration.get("params", {}).items():
            default = False if options.get("type") == "flag" else None
            fields[name] = Field(**options, default=default)
        mode = declaration["mode"]
        return ActionSpec(mode, self.extension, fields, history=mode == "read", extension=True, operations_first=True)

    def extension(self, work, args):
        if args.mode == "write":
            work.changed(self.namespace or "action", action=args.action, params=args.params, result=args.result)
        return work.response(stage=work.stage["id"], **{self.namespace or "result": args.result})


def require_capability(work, action, capability):
    if capability and capability not in work.uses:
        raise PermissionDenied(f"{work.model.name}: {action} requires {capability} in uses", action=action)
