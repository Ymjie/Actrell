"""Expose architecture operations from the Python functions that implement them."""

import inspect
from dataclasses import replace
from types import UnionType
from typing import Literal, Union, get_args, get_origin, get_type_hints

from .access import authorize
from .contracts import Command, Field
from .errors import PermissionDenied


def field_for(parameter, annotation):
    default = parameter.default
    required = default is inspect.Parameter.empty

    if get_origin(annotation) in (Union, UnionType):
        variants = [item for item in get_args(annotation) if item is not type(None)]
        if len(variants) != 1:
            raise TypeError(f"unsupported annotation for {parameter.name}")
        annotation = variants[0]

    repeated = get_origin(annotation) is list
    if repeated:
        annotation, = get_args(annotation)

    choices = ()
    if get_origin(annotation) is Literal:
        choices = get_args(annotation)
        annotation = str

    kind = {str: "str", int: "int", float: "number", bool: "flag", dict: "object"}.get(annotation)
    if kind is None:
        raise TypeError(f"unsupported annotation for {parameter.name}: {annotation}")

    return Field(kind, required=required, repeat=repeated,
                 default=None if required else default, choices=choices)


def parameters(function, metadata=None):
    signature = inspect.signature(function)
    args = list(signature.parameters.values())
    if not args or args[0].name != "work":
        raise TypeError(f"{function.__qualname__} must accept work first")

    hints = get_type_hints(function)
    fields = {}
    for parameter in args[1:]:
        if parameter.kind not in (parameter.POSITIONAL_OR_KEYWORD, parameter.KEYWORD_ONLY):
            raise TypeError(f"expected named parameter: {parameter.name}")
        field = field_for(parameter, hints.get(parameter.name, str))
        override = (metadata or {}).get(parameter.name)
        fields[parameter.name] = override if isinstance(override, Field) else replace(field, **(override or {}))

    if unknown := (metadata or {}).keys() - fields.keys():
        raise TypeError(f"unknown interface metadata: {sorted(unknown)}")
    return fields


def action(*, group, roles=("main",), mode="write", name=None, fields=None, params=None, **options):
    """Declare one API function, its caller roles and optional field details."""
    def decorate(function):
        if mode not in ("read", "write", "proposal"):
            raise ValueError(f"invalid interface mode: {mode}")
        documentation = inspect.getdoc(function) or ""
        description, _, examples = documentation.partition("Example:")

        def invoke(work, call):
            return function(work, **call.params)

        command = Command(
            mode, invoke if params is None else function,
            parameters(function, fields) if params is None else params,
            description.strip(), group=group,
            roles=tuple(roles), examples=tuple(line.strip() for line in examples.splitlines() if line.strip()),
            **options,
        )
        function.__trellis_command__ = command
        function.__trellis_name__ = name or function.__name__.replace("_", "-")
        return function

    return decorate


def collect(*modules):
    """Build an architecture API from functions explicitly declared in its modules."""
    commands = {"help": HELP}

    for module in modules:
        for function in vars(module).values():
            if not inspect.isfunction(function) or function.__module__ != module.__name__:
                continue
            command = getattr(function, "__trellis_command__", None)
            if command is None:
                continue
            name = function.__trellis_name__
            if name in commands:
                raise ValueError(f"duplicate or reserved architecture action: {name}")
            commands[name] = command
    return commands


def action_inputs(spec, target_fields):
    required = [key for key, field in spec.fields.items() if field.required]
    required.extend(spec.required_options)
    common = set(target_fields.values())
    if len(common) > 1:
        return required, {key: [field] if field else [] for key, field in target_fields.items()}
    required.extend(common - {None})
    return required, {}


def available_actions(work, candidates=None, *, brief=False):
    """Resolve permitted interfaces, their current targets and required fields."""
    actions, blocked, missing = [], {}, {}
    available_targets, missing_by_target = {}, {}
    for action in work.permissions:
        if candidates is not None and action not in candidates:
            continue
        spec = work.model.commands[action]
        try:
            authorize(work, action)
        except ValueError as exc:
            blocked[action] = str(exc)
            continue
        target_fields = {}
        if spec.targets:
            target_fields = spec.targets(work)
            if not target_fields:
                continue
            available_targets[action] = list(target_fields)
        actions.append(action)
        if brief and work.actor.primary and not any(target_fields.values()):
            continue
        required, by_target = action_inputs(spec, target_fields)
        if by_target:
            missing_by_target[action] = by_target
        if required:
            missing[action] = required
    result = {"actions": actions, "blocked": blocked, "missing": missing}
    if available_targets:
        result["targets"] = available_targets
    if missing_by_target:
        result["missing_by_target"] = missing_by_target
    return result


def task_context(work, *, brief=False):
    task = work.model.context(work, brief=brief)
    if "actions" not in task:
        task.update(available_actions(work, brief=brief))
    return task


def available(work, task):
    actions = set(task["actions"]).intersection(work.permissions)
    for name, spec in work.model.commands.items():
        if not spec.internal and (spec.public or name in actions):
            yield name, spec


def overview(work, *, brief=False):
    """Keep the main session small. Fetch individual signatures through help."""
    task = task_context(work, brief=brief)
    if not work.actor.primary:
        return task
    groups = sorted({spec.group for _, spec in available(work, task)})
    private = {"actions", "blocked", "missing", "targets", "missing_by_target"}
    return {**{k: v for k, v in task.items() if k not in private}, "groups": groups}


def describe_action(work, name, spec, task):
    item = spec.describe()
    for field in ("missing", "targets", "missing_by_target"):
        if name in task.get(field, {}):
            item[field] = task[field][name]
    if enrich := getattr(work.model, "describe_action", None):
        enrich(work, name, item, task)
    return item


def help_action(work, call):
    topic = call.params["topic"]
    task = task_context(work)
    visible = dict(available(work, task))
    if topic in visible:
        return work.response(action=topic, **describe_action(work, topic, visible[topic], task))
    groups = {}
    for name, spec in visible.items():
        groups.setdefault(spec.group, {})[name] = spec.description
    if topic is None:
        return work.response(groups=sorted(groups))
    if topic not in groups:
        reason = task.get("blocked", {}).get(topic, f"unknown or unavailable interface or group: {topic}")
        raise PermissionDenied(reason, action=topic)
    return work.response(group=topic, interfaces=groups[topic])


HELP = Command("read", help_action, {"topic": Field(positional=True)},
               "按用途查接口，或按接口名查参数和示例", public=True, group="工作项")
