"""Goal lifetime, durable revisions and architecture-independent evidence."""
from __future__ import annotations

import fcntl
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .. import gateway
from ..architecture import Architecture
from ..catalog import read_json
from ..discovery import Directory, manifest, requirements
from ..operations import fingerprint, write_json
from ..project import identifier, names


def nonempty(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("expected a nonempty value")
    return text.strip()


def activate(host, args):
    project = host.project
    legacy = gateway.application(args.application, project).legacy if args.application else None
    name, source = project.select(args.user_architecture, args.architecture, legacy)
    model = Architecture(name, project=project)
    model.check()
    features = list(dict.fromkeys([*model.required_features, *names(args.require, "features")]))
    model.require(host, features, source, persistent=args.persist)
    gid = "g-" + uuid4().hex
    outcome = nonempty(args.outcome)
    workspace = (args.workspace or project.root / "work" / gid).expanduser().resolve()
    if workspace.is_relative_to(project.state):
        raise ValueError("choose a workspace outside project state")
    data = {
        "schema_version": 1, "goal_id": gid, "revision": 1, "status": "active", "project": str(project.root),
        # The persisted v1 field is a ceiling. Live availability belongs to each host call.
        "host": host.name, "available": sorted(host.allowed), "workspace": str(workspace),
        "architecture": {"id": name, "chosen_by": source, "version": model.version,
                         "instance_id": "org-" + uuid4().hex, "settings": model.driver.settings},
        "outcome": outcome, "constraints": names(args.constraint, "constraints"), "features": features,
        "acceptance": list(dict.fromkeys(names(args.criterion, "criteria"))) or [outcome],
        "versions": {}, "artifacts": {}, "latest": {}, "assignments": {}, "operations": {},
        "decisions": [], "evidence": [], "native": None,
    }
    directory = project.state / "goals" / gid if args.persist else None
    goal = Goal(host, data, directory, architecture=model)
    model.driver.observe("activated", data, {})
    if directory:
        write_json(directory / "goal.json", data)
    return goal


class Store:
    """Keep goal transactions short. A subprocess runs between two transactions."""

    def __init__(self, host, goal_id, actor="main", revision=None, state=None):
        self.host = host
        self.actor = actor
        self.revision = revision
        self.state = state
        self.directory = None
        if goal_id == "-":
            if not isinstance(state, dict):
                raise ValueError("pass the previous goal response on stdin")
            self.state = state.get("state", state)
            if not isinstance(self.state, dict) or "goal_id" not in self.state:
                raise ValueError("expected goal state")
            self.goal_id = identifier(self.state["goal_id"])
        else:
            self.goal_id = identifier(goal_id)
            self.directory = host.project.state / "goals" / self.goal_id

    @contextmanager
    def edit(self):
        if not self.directory:
            yield self.load(self.state)
            return
        path = self.directory / "goal.json"
        with (self.directory / "goal.lock").open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            data = read_json(path)
            goal = self.load(data)
            before = data["revision"]
            yield goal
            if data["revision"] != before:
                write_json(path, data)

    def validate(self, data):
        if (data.get("schema_version") != 1 or data.get("goal_id") != self.goal_id
                or data.get("project") != str(self.host.project.root) or data.get("host") != self.host.name):
            raise ValueError("goal, project, schema or host mismatch")
        if type(data.get("revision")) is not int or not isinstance(data.get("architecture"), dict):
            raise ValueError("invalid goal state")
        if self.revision is not None and self.revision != data["revision"]:
            raise ValueError(f"stale goal revision, current: {data['revision']}")

    def load(self, data):
        self.validate(data)
        self.revision = None
        return Goal(self.host, data, self.directory, self.actor)


class Goal:
    def __init__(self, host, data, directory, actor="main", architecture=None):
        self.host = host
        self.data = data
        self.directory = directory
        self.host.allowed.intersection_update(data["available"])
        info = data["architecture"]
        self.architecture = architecture or Architecture(info["id"], project=host.project, settings=info["settings"])
        if self.architecture.version != info["version"]:
            raise ValueError("bound architecture version changed")
        if directory:
            self.architecture.driver.directory = directory / "architecture" / identifier(info["instance_id"])
        self.assignment = None
        if actor != "main":
            self.assignment = data["assignments"].get(actor)
            if self.assignment and self.assignment["status"] == "prepared":
                raise ValueError("assignment awaiting host binding. Retry context after the parent confirms bind")
            if not self.assignment or self.assignment["status"] != "bound":
                raise ValueError("unknown or inactive assignment")
        self.actor = {"id": actor, "identity": self.assignment["identity"] if self.assignment else "main"}
        self.architecture.driver.actor_id = actor
        self.catalog = Directory(host, self)

    def response(self, **result):
        envelope = {k: self.data[k] for k in ("goal_id", "revision", "status")}
        if self.directory is None:
            envelope["state"] = self.data
        return {**envelope, **result}

    def context(self):
        data, model = self.data, self.architecture
        info = {k: v for k, v in data["architecture"].items() if k != "settings"}
        actions = self.actions()
        result = {"architecture": info, "actor": self.actor, **self.host.describe(),
                  "required_features": data["features"],
                  "actions": actions, "roles": list(model.roles) if actions is None or "delegate" in actions else [],
                  "commands": list(model.driver.commands()) if actions is None or "command" in actions else [],
                  "constraints": data["constraints"], "acceptance": data["acceptance"], "outcome": data["outcome"]}
        if self.assignment:
            request = self.assignment
            path = model.role_file(request["role"])
            result["stale"] = self.stale(request["inputs"])
            result.update({k: request[k] for k in ("responsibility", "question", "constraints", "inputs", "output_dir",
                                                   "acceptance", "capabilities", "task_id", "coordination")})
        else:
            path = model.main
            result.update(workspace=data["workspace"], current=data["latest"])
        result["instructions"] = path.read_text(encoding="utf-8") if path else ""
        return result

    def actions(self):
        permissions = self.architecture.permissions
        if permissions is None:
            return None
        actions = list(permissions.get(self.actor["identity"], []))
        hidden = set()
        if not self.directory:
            hidden.update(("workspace", "command", "delegate", "bind", "control", "receive"))
        if "local-files" not in self.host.available:
            hidden.update(("export", "publish"))
        if "control" not in self.host.allowed:
            hidden.add("control")
        if self.assignment and not self.assignment["output_dir"]:
            hidden.update(("invoke", "publish", "export", "command"))
        if "delegate" in actions and "delegate" not in hidden:
            try:
                self.host.require("delegation", proposal=True)
                self.authorize("delegate", preview=True)
            except ValueError:
                hidden.add("delegate")
        return [action for action in actions if action not in hidden]

    def authorize(self, action, **details):
        status = self.data["status"]
        recovery = action in ("control", "receive", "resume", "reconcile", "cancel")
        if status in ("complete", "cancelled") or (status != "active" and not recovery):
            raise ValueError(f"goal is {status}")
        if not recovery:
            self.host.require(*self.architecture.requires)
        if self.assignment:
            request = self.assignment
            if action in ("publish", "export", "invoke", "command") and not request["output_dir"]:
                raise ValueError("read-only assignment")
            if (action == "invoke" and details["capability"] not in request["capabilities"]
                    and not (request["task_id"] and details["capability"].startswith(request["task_id"] + ":"))):
                raise ValueError("capability outside assignment")
            if action not in ("control", "receive") and self.stale(request["inputs"]):
                raise ValueError("assignment inputs are stale")
        permission = "manage" if action in ("cancel", "resume", "reconcile") else action
        self.architecture.authorize(permission, self.actor, self.data, **details)

    def changed(self, event, **details):
        self.data["revision"] += 1
        self.architecture.driver.observe(event, self.data, {**details, "actor": self.actor["id"]})

    def check_module(self, module, item=None, *, remember=False, task=None):
        app = module.application
        key = f"{app.name}:{module.name}"
        versions = {app.name: app.version, key: module.version}
        if item:
            self.architecture.require(self.host, item.get("features", []), persistent=self.directory is not None)
            prefix = f"{key}:{task}" if task else key
            versions[f"{prefix}:{item['id']}"] = manifest(module, item)["capability"]
        saved = self.data["versions"]
        for name, version in versions.items():
            if saved.get(name, version) != version:
                raise ValueError(f"{name}: bound version changed")
        if remember:
            saved.update(versions)
            guidance = module.guidance(item or {})
            for field, values in (("acceptance", guidance["acceptance"]), ("constraints", guidance["policies"]),
                                  ("features", (item or {}).get("features", []))):
                self.data[field] = list(dict.fromkeys(self.data[field] + values))

    def output_path(self, path):
        self.host.require("local-files")
        folder = self.assignment["output_dir"] if self.assignment else self.data["workspace"]
        if not folder:
            raise ValueError("read-only assignment")
        root = Path(folder)
        target = (root / Path(path).expanduser()).resolve()
        if target == root or not target.is_relative_to(root) or target.is_relative_to(self.host.project.state):
            raise ValueError(f"outside workspace: {path}")
        for member in self.data["assignments"].values():
            if member["output_dir"] and member["parent"] == self.actor["id"] and member["status"] in ("prepared", "bound"):
                if target.is_relative_to(member["output_dir"]):
                    raise ValueError("reserved for another member")
        if any(artifact["path"] == str(target) for artifact in self.data["artifacts"].values()):
            raise ValueError("immutable artifact path already registered")
        return target

    def stale(self, refs):
        pending, checked = list(refs), set()
        while pending:
            key = pending.pop()
            if key in checked:
                continue
            checked.add(key)
            item = self.data["artifacts"].get(key)
            if not item or self.data["latest"].get(item["name"]) != key:
                return True
            try:
                path = Path(item["path"])
                if path.resolve() != path or fingerprint(path) != item["digest"]:
                    return True
            except (ValueError, OSError):
                return True
            pending.extend(item["sources"])
        return False

    def artifact(self, ref, fmt=None):
        if self.stale([ref]):
            raise ValueError(f"missing or stale artifact: {ref}")
        item = self.data["artifacts"][ref]
        if self.assignment and ref not in self.assignment["inputs"] and item["actor"] != self.actor["id"]:
            raise ValueError(f"outside assignment: {ref}")
        if fmt and item["format"] != fmt:
            raise ValueError(f"format mismatch: {ref} needs {fmt}")
        return item

    def check_sources(self, name, sources):
        pending = set(sources)
        visited = set()
        while pending:
            ref = pending.pop()
            visited.add(ref)
            item = self.data["artifacts"][ref]
            if item["name"] == name:
                raise ValueError(f"{name} would invalidate its own source, choose a distinct output name")
            pending.update(set(item["sources"]) - visited)

    def register(self, name, fmt, path, sources, *, operation=None, original=False, actor=None):
        identifier(name)
        previous = self.data["latest"].get(name)
        if previous:
            old = self.data["artifacts"][previous]
            if old["original"] != original or old["actor"] != (actor or self.actor["id"]):
                raise ValueError(f"cannot replace another owner's artifact: {name}")
            if original and old["path"] == str(path) and old["format"] == fmt and not self.stale([previous]):
                return old
        for key in sources:
            self.artifact(key)
        self.check_sources(name, sources)
        ref = f"{name}@{int(previous.split('@')[1]) + 1 if previous else 1}"
        item = {"ref": ref, "name": name, "format": nonempty(fmt), "path": str(path), "digest": fingerprint(path),
                "sources": list(sources), "actor": actor or self.actor["id"], "operation": operation, "original": original}
        self.data["artifacts"][ref] = item
        self.data["latest"][name] = ref
        return item

    def observed(self, key, versions):
        return [op["operation_id"] for op in self.data["operations"].values()
                if op.get("published", op["capability"]) == key and op["versions"] == versions and op["status"] == "success"
                and not self.stale([*op["inputs"].values(), *op["artifacts"]])]

    def accepted(self):
        return {key for key, a in self.data["assignments"].items()
                if a["status"] == "returned" and a["reply"]["verdict"] == "accepted"
                and not self.stale(a["inputs"]) and self.receipt_valid(a)}

    @staticmethod
    def receipt_valid(request):
        try:
            return all(fingerprint(Path(path)) == digest for path, digest in request["reply"]["artifacts"].items())
        except (ValueError, OSError):
            return False

    def diagnose(self):
        data = self.data
        issues = []
        try:
            self.architecture.require(self.host, data["features"])
        except ValueError as exc:
            issues.append(str(exc))
        for key, version in data["versions"].items():
            try:
                if key.count(":") >= 2:
                    task = None
                    if key.count(":") == 3:
                        task_id, _, tool = key.rpartition(":")
                        module, task = gateway.resolve(task_id, self.host.project, self.architecture)
                        item = module.capabilities(task).get(tool)
                        if not item:
                            raise ValueError(f"unavailable task tool: {key}")
                    else:
                        module, item = self.catalog.capability(key)
                    self.check_module(module, item, task=task)
                    module.command(item)
                    if task is None:
                        module.contracts_for(item)
                    requirements(self.host, item, self.architecture)
                elif ":" in key:
                    self.check_module(self.catalog.module(key))
                elif gateway.application(key, self.host.project).version != version:
                    issues.append(f"{key}: bound version changed")
            except (ValueError, OSError) as exc:
                issues.append(str(exc))
        current = data["latest"].values()
        return {"issues": sorted(set(issues)), "stale": [ref for ref in current if self.stale([ref])],
                "pending_operations": [k for k, op in data["operations"].items() if op["status"] == "pending"],
                "pending_assignments": {k: a.get("session_id") for k, a in data["assignments"].items()
                                        if a["status"] in ("prepared", "bound")}}

    def finish(self, deliver, check):
        self.authorize("finish", deliver=deliver)
        report = self.diagnose()
        accepted = self.accepted()
        data = self.data
        gaps = list(report["issues"])
        for field in ("pending_assignments", "pending_operations"):
            if report[field]:
                gaps.append(f"{field}: {list(report[field])}")
        if self.stale(deliver):
            gaps.append("missing or stale deliverable")
        stale_inputs = [ref for ref in report["stale"] if data["artifacts"][ref]["original"]]
        if stale_inputs:
            gaps.append(f"changed original inputs: {stale_inputs}")
        covered = set()
        for criterion in data["acceptance"]:
            valid = [item for item in data["evidence"] if item["criterion"] == criterion and not self.stale(item["refs"])
                     and (not item["receipt"] or item["receipt"] in accepted)]
            if not valid:
                gaps.append(f"missing current evidence: {criterion}")
            for item in valid:
                covered.update(item["refs"])
        if set(deliver) - covered:
            gaps.append(f"deliverables without evidence: {sorted(set(deliver) - covered)}")
        gaps.extend(self.architecture.driver.gaps(data, accepted, deliver))
        if not gaps and not check:
            data.update(status="complete", deliver=deliver)
            self.changed("completed", deliver=deliver)
        return self.response(ready=not gaps, gaps=gaps, deliver=deliver)
