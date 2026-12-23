"""Reserve operation IDs before execution, then reconcile the recorded result exactly once."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .. import gateway
from ..catalog import APP_SCHEMA, read_json
from ..discovery import manifest, requirements
from ..operations import fingerprint, new_operation_id, result_path, validate_operation_id
from ..project import identifier


def named_values(values):
    provided = {}
    for raw in values:
        key, _, value = raw.partition("=")
        if not value or key in provided or "\x00" in value:
            raise ValueError(f"expected a unique name=value: {raw}")
        provided[identifier(key)] = value
    return provided


def ports(values, expected):
    provided = named_values(values)
    if provided.keys() != expected.keys():
        raise ValueError(f"expected ports {list(expected)}, got {list(provided)}")
    return provided


def tool_arguments(item, values, arguments):
    if arguments:
        if values:
            raise ValueError("choose named parameters or legacy arguments")
        return arguments
    declared = item.get("parameters", {})
    provided = named_values(values)
    unknown = provided.keys() - declared.keys()
    if unknown:
        raise ValueError(f"unknown parameters: {sorted(unknown)}")
    required = {name for name, spec in declared.items() if spec.get("required")}
    missing = required - provided.keys()
    if missing:
        raise ValueError(f"missing parameters: {sorted(missing)}")
    return [f"--{key}={provided[key]}" for key in sorted(provided)]


def reservations(goal):
    for op in goal.data["operations"].values():
        if op["status"] == "pending":
            yield from op["outputs"].values()


def ensure_free(goal, name, path):
    if any(name == item["name"] or str(path) == item["path"] for item in reservations(goal)):
        raise ValueError("pending operation has reserved this artifact")


def outputs_for(goal, values, formats):
    result = {}
    for port, raw in ports(values, formats).items():
        name, sep, value = raw.partition("=")
        name, path = (identifier(name), value) if sep else (port, raw)
        target = goal.output_path(path)
        ensure_free(goal, name, target)
        if target.exists() or any(name == item["name"] or str(target) == item["path"] for item in result.values()):
            raise ValueError(f"expected a new unique output: {raw}")
        previous = goal.data["latest"].get(name)
        if previous:
            artifact = goal.data["artifacts"][previous]
            if artifact["original"] or artifact["actor"] != goal.actor["id"]:
                raise ValueError(f"reserved artifact: {name}")
        result[port] = {"name": name, "path": str(target), "format": formats[port]}
    return result


def reconcile(goal, operation):
    record = result_path(Path(operation["run_dir"]), operation["operation_id"])
    if not record.exists():
        return
    result = read_json(record)
    if (result.get("binding") != operation["binding"] or result.get("operation_id") != operation["operation_id"]
            or result.get("capability_id") != operation["capability"].split(":")[-1]):
        raise ValueError("operation record belongs to a different request")
    sources = list(operation["inputs"].values())
    outputs = operation["outputs"]
    status = result["status"]
    if status == "success":
        try:
            valid = all(Path(item["path"]).resolve() == Path(item["path"])
                        and fingerprint(Path(item["path"])) == result.get("outputs", {}).get(port)
                        for port, item in outputs.items())
        except (ValueError, OSError):
            valid = False
        if not valid or goal.stale(sources):
            status = "stale"
        elif goal.data["status"] in ("cancelled", "cancelling"):
            status = "cancelled"
        else:
            for item in outputs.values():
                artifact = goal.register(item["name"], item["format"], Path(item["path"]), sources,
                                         actor=operation["binding"]["actor"], operation=operation["operation_id"])
                operation["artifacts"].append(artifact["ref"])
    for key in ("stdout_path", "stderr_path", "error", "exit_code"):
        operation[key] = result[key]
    operation["status"] = status
    goal.changed("operation", id=operation["operation_id"], status=status)


def report(goal, operation, cached=False):
    fields = ("operation_id", "capability", "status", "exit_code", "stdout_path", "stderr_path", "error", "artifacts")
    result = {k: operation[k] for k in fields if k in operation}
    if operation["artifacts"]:
        refs = {goal.data["artifacts"][ref]["name"]: ref for ref in operation["artifacts"]}
        result["outputs"] = {port: {"ref": refs[item["name"]], "format": item["format"]}
                             for port, item in operation["outputs"].items()}
    if operation["status"] == "success" and goal.stale([*operation["inputs"].values(), *operation["artifacts"]]):
        result["status"] = "stale"
    return goal.response(operation=result, reused=cached, **operation["guidance"])


def invoke(store, args, arguments):
    task = None
    with store.edit() as goal:
        if args.command == "run":
            module, task = gateway.resolve(args.task, goal.host.project, goal.architecture)
            item = module.capabilities(task).get(args.tool)
            if not item:
                raise ValueError(f"unavailable capability: {args.tool}")
            key = f"{args.task}:{args.tool}"
            run_dir = goal.output_path(args.run_dir)
        else:
            key = args.capability
            module, item = goal.catalog.capability(key)
            run_dir = goal.directory or Path(goal.data["workspace"]) / ".operations" / goal.data["goal_id"]
        requirements(goal.host, item, goal.architecture)
        module.command(item)
        inputs = ports(args.input, item.get("input", {}))
        goal.authorize("invoke", capability=key, effect=item["effect"], inputs=inputs, outputs=args.output)
        public = task is None or "catalogs" not in module.task(task)
        if arguments and (module.application.schema == APP_SCHEMA or item.get("parameters")):
            raise ValueError("use declared parameters with --param or --request")
        arguments = tool_arguments(item, args.param, arguments)
        if public:
            module.contracts_for(item)
        goal.check_module(module, item if public else None)
        op_id = validate_operation_id(args.operation or new_operation_id(item["id"]))
        spec = [key, goal.actor["id"], inputs, args.output, arguments, str(run_dir), manifest(module, item)]
        signature = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
        previous = goal.data["operations"].get(op_id)
        if previous:
            if previous["signature"] != signature:
                raise ValueError("operation ID already attached to a different request")
            if previous["status"] == "pending":
                reconcile(goal, previous)
            return report(goal, previous, cached=True)
        sources = {k: goal.artifact(ref, item["input"][k])["path"] for k, ref in inputs.items()}
        outputs = outputs_for(goal, args.output, item.get("output", {}))
        for out in outputs.values():
            goal.check_sources(out["name"], inputs.values())
        if result_path(run_dir, op_id).exists() or (run_dir / "operations" / op_id).exists():
            raise ValueError("operation record already exists outside this goal")
        binding = {"goal_id": goal.data["goal_id"], "instance_id": goal.data["architecture"]["instance_id"],
                   "actor": goal.actor["id"], "signature": signature, "input": sources,
                   "output": {k: out["path"] for k, out in outputs.items()}, "refs": inputs}
        published = f"{module.application.name}:{module.name}:{item['id']}" if public else None
        operation = {"operation_id": op_id, "signature": signature, "capability": key, "inputs": inputs,
                     "published": published,
                     "outputs": outputs, "artifacts": [], "versions": manifest(module, item), "status": "pending",
                     "run_dir": str(run_dir), "binding": binding, "guidance": module.guidance(item)}
        goal.check_module(module, item, remember=True, task=None if public else task)
        goal.data["operations"][op_id] = operation
        goal.changed("reserved", id=op_id)

    # Long-running tools never hold the goal lock. The manifest is the recovery receipt.
    for output in outputs.values():
        Path(output["path"]).parent.mkdir(parents=True, exist_ok=True)
    module.execute(item, arguments, run_dir, task=task, operation_id=op_id, binding=binding)
    with store.edit() as goal:
        operation = goal.data["operations"][op_id]
        if operation["status"] == "pending":
            reconcile(goal, operation)
        return report(goal, operation)
