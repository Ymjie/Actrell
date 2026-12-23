"""Progressive host discovery. Public contracts come from module catalogs, independently of tasks."""
from __future__ import annotations

from . import __version__, gateway
from .catalog import CatalogError, read_json, resource, search_capabilities
from .registry import Module, discover


def manifest(module, item):
    return {"application": module.application.version, "module": module.version,
            "capability": item.get("version", module.version)}


def requirements(host, item, architecture=None):
    host.require(item["effect"], *item.get("requires", []))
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
            apps[name] = {"summary": app.summary, "version": app.version, "recommendations": app.recommendations}
        models = self.project.summaries()
        for spec in models.values():
            spec["missing"] = sorted(set(spec.get("requires", [])) - self.host.available)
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
            requirements(self.host, item, self.architecture)
            if self.goal:
                self.goal.check_module(module, item)
                self.goal.authorize("invoke", capability=key, effect=item["effect"])
        except (ValueError, OSError) as exc:
            return {"callable": False, "reason": str(exc)}
        return {"callable": True, "scope": "goal" if self.goal else "host"}

    def describe(self, key):
        if key.count(":") == 1:
            module = self.module(key)
            return {"id": key, "summary": module.summary, "version": module.version,
                    **module.guidance({}), **gateway.Resources(module).index()}
        module, item = self.capability(key)
        return {**{k: v for k, v in item.items() if k not in ("argv", "legacy_argv", "public")},
                "id": key, "versions": manifest(module, item), **module.guidance(item),
                **gateway.Resources(module).index(), **self.availability(module, item, key)}

    def browse(self, name, query=None):
        app = gateway.application(name, self.project, self.architecture)
        modules, tools, tasks, issues = {}, {}, {}, {}
        reference_only = []
        for entry in discover(app):
            prefix = f"{name}:{entry}"
            try:
                module = Module(entry, app)
                modules[prefix] = self.describe(prefix)
                for task in module.tasks:
                    task_id = f"{prefix}:{task}"
                    tasks[task_id] = module.task(task)["title"]
                    if not module.capabilities(task):
                        reference_only.append(task_id)
                for item in search_capabilities(module.published.values(), query):
                    key = f"{prefix}:{item['id']}"
                    brief = {k: item[k] for k in ("summary", "input", "output", "effect", "limits", "features") if k in item}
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
                for path in declaration.get("catalogs", []):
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
        missing = sorted(promised - found["capabilities"].keys())
        for key in found["capabilities"]:
            description = self.describe(key)
            observed = self.goal.observed(key, description["versions"]) if self.goal else []
            tools[key] = {k: description[k] for k in ("callable", "limits", "versions", "reason") if k in description}
            tools[key].update(verified=bool(observed), evidence=observed)
        unavailable = [key for key, item in tools.items() if not item["callable"]]
        verified = sorted(key for key, item in tools.items() if item["verified"])
        return {"ok": not (issues or missing or unavailable), "scope": "public_contract",
                "reference_only_tasks": found["reference_only_tasks"], "verified": verified,
                "declared": sorted(promised), "missing": missing,
                "unavailable": unavailable, "capabilities": tools, "materials": materials, "issues": issues}
