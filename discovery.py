"""Progressive host discovery. Public contracts come from module catalogs, independently of tasks."""
from __future__ import annotations

from . import __version__, gateway
from .catalog import APP_SCHEMA, LOCAL_EFFECTS, PUBLIC_FIELDS, CatalogError, read_json, resource, search_capabilities
from .interface import request_schema
from .registry import Module, discover


def public_fields(item):
    return {key: item[key] for key in PUBLIC_FIELDS if key in item}


def manifest(module, item):
    return {"application": module.application.version, "module": module.version,
            "capability": item.get("version", module.version)}


def requirements(host, item, architecture=None):
    required = set(item.get("requires", []))
    if item["effect"] in LOCAL_EFFECTS:
        required.add(item["effect"])
    host.require(*required)
    if architecture:
        architecture.require(host, item.get("features", []))


class Directory:
    def __init__(self, host, goal=None):
        self.host = host
        self.project = host.project
        self.goal = goal
        self.architecture = goal.architecture if goal else None

    def overview(self):
        apps = {}
        for name in self.project.applications():
            app = gateway.application(name, self.project)
            apps[name] = {"summary": app.summary, "version": app.version, "schema_version": app.schema,
                          "recommendations": app.recommendations}
        models = self.project.summaries()
        for spec in models.values():
            required = set(spec.get("requires", []))
            for feature in spec.get("required_features", []):
                required.update(spec.get("feature_requires", {}).get(feature, []))
            spec["missing"] = sorted(required - self.host.available)
        return {"trellis": __version__, **self.host.describe(), "applications": apps, "architectures": models,
                "default_architecture": self.project.default}

    def module(self, key):
        if key.count(":") != 1:
            raise CatalogError("expected app:module")
        app, name = key.split(":")
        return Module(name, gateway.application(app, self.project, self.architecture))

    def capability(self, key):
        prefix, _, name = key.rpartition(":")
        module = self.module(prefix)
        item = module.published.get(name)
        if not item:
            raise CatalogError(f"unpublished capability: {key}")
        return module, item

    def availability(self, module, item, key):
        try:
            module.command(item)
            if module.application.schema == APP_SCHEMA:
                module.contracts_for(item)
            requirements(self.host, item, self.architecture)
            if self.goal:
                self.goal.check_module(module, item)
                permissions = self.architecture.permissions
                if (self.goal.actor["identity"] == "main" and permissions is not None
                        and "invoke" not in permissions.get("main", [])
                        and "delegation" in self.host.available and "delegate" in self.goal.actions()):
                    roles = [role for role in self.architecture.roles
                             if "invoke" in permissions.get(self.architecture.identity(role), [])]
                    if roles:
                        return {"callable": False, "scope": "goal", "via_roles": roles,
                                "reason": "delegate with --capability and a dedicated --output-dir"}
                self.goal.authorize("invoke", capability=key, effect=item["effect"])
        except (ValueError, OSError) as exc:
            return {"callable": False, "reason": str(exc)}
        return {"callable": True, "scope": "goal" if self.goal else "host"}

    def describe(self, key):
        if key.count(":") == 1:
            module = self.module(key)
            return {"id": key, "summary": module.summary, "version": module.version,
                    **module.guidance({}), **gateway.Resources(module).index()}
        prefix, _, name = key.rpartition(":")
        module = self.module(prefix)
        item = module.published.get(name)
        if not item:
            if name not in module.tasks:
                raise CatalogError(f"unpublished capability or task: {key}")
            tools = list(module.capabilities(name))
            return {"id": key, "module_id": prefix, "kind": "task", "title": module.task(name)["title"],
                    "execution": "registered_tools" if tools else "reference_only", "tools": tools,
                    "context": f"context {key}"}
        contracts = module.contracts_for(item)
        result = {**public_fields(item), "kind": "capability",
                  "id": key, "versions": manifest(module, item), **module.guidance(item),
                  "contracts": contracts, **gateway.Resources(module).index(),
                  **self.availability(module, item, key)}
        if module.application.schema == APP_SCHEMA:
            result["request_schema"] = request_schema(item, contracts)
        return result

    def interfaces(self, keys):
        """Keep task and assignment context usable if a bound capability disappears."""
        result = {}
        for key in keys:
            try:
                result[key] = self.describe(key)
            except (ValueError, OSError) as exc:
                result[key] = {"id": key, "callable": False, "reason": str(exc)}
        return result

    def browse(self, target, query=None):
        name, separator, selected = target.partition(":")
        app = gateway.application(name, self.project, self.architecture)
        entries = discover(app)
        if separator and selected not in entries:
            raise CatalogError(f"unknown module: {target}")
        modules, tools, tasks, issues = {}, {}, {}, {}
        reference_only = []
        compare = bool(selected or query)
        for entry in [selected] if selected else entries:
            prefix = f"{name}:{entry}"
            try:
                module = Module(entry, app)
                candidates = search_capabilities(module.published.values(), query)
                if query and not candidates:
                    continue
                modules[prefix] = {"summary": module.summary, "version": module.version}
                if compare:
                    modules[prefix].update(gateway.Resources(module).index())
                candidate_ids = {item["id"] for item in candidates}
                for task in module.tasks:
                    task_tools = module.capabilities(task)
                    if query and not candidate_ids.intersection(task_tools):
                        continue
                    task_id = f"{prefix}:{task}"
                    tasks[task_id] = module.task(task)["title"]
                    if not task_tools:
                        reference_only.append(task_id)
                for item in candidates:
                    key = f"{prefix}:{item['id']}"
                    brief = {"summary": item["summary"]}
                    if compare:
                        brief.update({k: item[k] for k in ("input", "output", "effect", "limits", "features") if k in item})
                    tools[key] = {**brief, **self.availability(module, item, key)}
            except (ValueError, OSError) as exc:
                issues[prefix] = str(exc)
        return {"application": name, "modules": modules, "capabilities": tools, "tasks": tasks,
                "reference_only_tasks": reference_only, "issues": issues}

    def audit(self, name):
        """Start with raw promises so an omitted or broken registration cannot disappear."""
        app = gateway.application(name, self.project, self.architecture)
        found = self.browse(name)
        issues = found["issues"]
        promised, materials = set(), {}
        for entry in discover(app):
            prefix = f"{name}:{entry}"
            root = (app.modules / entry).resolve()
            if not root.is_relative_to(app.modules.resolve()):
                issues[prefix] = "external module"
                continue
            try:
                declaration = read_json(resource(root, "module.json"))
                catalogs = declaration.get("catalogs", [])
                if app.schema == APP_SCHEMA and (root / "capabilities/public.json").is_file():
                    catalogs = ["capabilities/public.json"]
                for path in catalogs:
                    raw = read_json(resource(root, path))
                    for item in raw.get("capabilities", []):
                        if isinstance(item, dict) and item.get("public", True) is True:
                            promised.add(f"{prefix}:{item.get('id')}")
                module = self.module(prefix)
                materials[prefix] = gateway.Resources(module).index()
                for task in module.tasks:
                    view = gateway.TaskView(module, task)
                    view.describe()
                    for item in module.capabilities(task).values():
                        module.command(item)
                    materials[f"{prefix}:{task}"] = view.index()
            except (ValueError, OSError, TypeError) as exc:
                issues[prefix] = str(exc)
        tools = {}
        for key in found["capabilities"]:
            try:
                description = self.describe(key)
            except (ValueError, OSError) as exc:
                issues[key] = str(exc)
                continue
            observed = self.goal.observed(key, description["versions"]) if self.goal else []
            tools[key] = {k: description[k] for k in ("callable", "via_roles", "limits", "versions", "reason") if k in description}
            tools[key].update(verified=bool(observed), evidence=observed)
        missing = sorted(promised - tools.keys())
        unavailable = [key for key, item in tools.items() if not item["callable"] and not item.get("via_roles")]
        verified = sorted(key for key, item in tools.items() if item["verified"])
        return {"ok": not (issues or missing or unavailable), "scope": "public_contract",
                "reference_only_tasks": found["reference_only_tasks"], "verified": verified,
                "declared": sorted(promised), "missing": missing,
                "unavailable": unavailable, "capabilities": tools, "materials": materials, "issues": issues}
