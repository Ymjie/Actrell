"""Durable goal snapshots. The goal file is the only commit point."""

from __future__ import annotations

import fcntl
import hashlib
import hmac
import json
import re
import shutil
from contextlib import contextmanager, suppress
from copy import deepcopy
from uuid import uuid4

from .artifacts import Artifacts, artifact_name, overlaps
from .coordination import MemberEnvironment
from .declarations import identifier, names, read_json
from .storage import write_json

DRIVER_GOAL_FIELDS = (
    "work_id", "revision", "status", "outcome", "constraints", "acceptance", "requirements", "current_stage",
    "stages", "artifacts", "latest", "expected", "evidence", "decisions", "deliveries",
)


def driver_assignment(record, api):
    item = deepcopy({key: value for key, value in record.items() if key != "member_key_digest"})
    if api == 2:
        item["goal_id"] = item["work_id"]
    return item


def nonempty(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonempty string")
    return value.strip()


def distinct(values):
    return list(dict.fromkeys(values))


def signature(payload):
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def new_stage(model, chosen_by, name, reason, number, requirements, inherited, local):
    model.check()
    local = distinct(names(local, "stage requirements"))
    return {
        "id": f"s{number}",
        "name": nonempty(name),
        "architecture": model.name,
        "version": model.version,
        "chosen_by": chosen_by,
        "reason": nonempty(reason),
        "instance_id": "org-" + uuid4().hex,
        "settings": deepcopy(model.driver.settings),
        "status": "active",
        "inherited": inherited,
        "snapshot": None,
        "stage_requirements": local,
        "features": distinct([*model.required_features, *requirements, *local]),
    }


def activate(host, args, load_model, *, capacity=None):
    project = host.project
    name, by = project.select(args.architecture, args.by)
    model = load_model(name)
    requirements = distinct(names(args.require, "features"))
    stage = new_stage(model, by, args.name or name, args.reason or by, 1, requirements, [], args.stage_require)
    model.require(host, stage["features"], by)
    gid = "w-" + uuid4().hex
    workspace = project.directory(args.workspace or f"work/{gid}")
    if overlaps(workspace, project.state) or (workspace.exists() and not workspace.is_dir()):
        raise ValueError("choose a workspace outside project state")
    destination = None
    if args.delivery_dir:
        folder = project.directory(args.delivery_dir)
        if overlaps(folder, project.state) or workspace.is_relative_to(folder):
            raise ValueError("invalid delivery directory")
        destination = str(folder)
    expected = [artifact_name(key) for key in args.expect]
    if len({name.casefold() for name in expected}) != len(expected):
        raise ValueError("duplicate expected name")
    outcome = nonempty(args.outcome)
    data = {
        "schema_version": 3,
        "work_id": gid,
        "revision": 1,
        "status": "active",
        "project": str(project.root),
        "host": host.name,
        "host_features": sorted(host.supported),
        "recovery_actions": list(host.recovery_actions),
        "main_history": [host.identity()],
        "native": None,
        "workspace": str(workspace),
        "outcome": outcome,
        "constraints": names(args.constraint, "constraints"),
        "acceptance": distinct(names(args.criterion, "criteria")) or [outcome],
        "requirements": requirements,
        "current_stage": "s1",
        "stages": {"s1": stage},
        "assignments": {},
        "artifacts": {},
        "latest": {},
        "expected": expected,
        "delivery_dir": destination,
        "deliveries": {},
        "requests": {},
        "member_requests": {},
        "decisions": [],
        "evidence": [],
    }
    store = Store(host, gid, load_model, capacity=capacity)
    goal = WorkItem(store, data, model)
    driver = goal.policy_driver()
    driver.observe("activated", driver.goal, {})
    response = goal.response(**goal.context())
    store.directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    workspace_created = False
    try:
        try:
            workspace.mkdir(parents=True, mode=0o700)
            workspace_created = True
        except FileExistsError:
            if not workspace.is_dir() or workspace.resolve() != workspace:
                raise
        (store.directory / "goal.lock").touch(mode=0o600)
        store.write(goal)
    except BaseException:
        if not store.path.exists():
            shutil.rmtree(store.directory, ignore_errors=True)
            if workspace_created:
                with suppress(OSError):
                    workspace.rmdir()
        raise
    return response


class ConcurrentChange(Exception):
    """The caller may re-evaluate a side-effect-free command against a fresh snapshot."""


class Store:
    def __init__(
        self, host, work_id, load_model, actor="main", revision=None, *,
        resuming=False, project=None, member_key=None, capacity=None,
    ):
        self.load_model = load_model
        self.host = host
        self.project = host.project if host is not None else project
        self.actor = actor
        self.member_key = member_key
        self.capacity = capacity or {}
        self.revision = revision
        self.resuming = resuming
        self.work_id = identifier(work_id)
        self.directory = self.project.state / "work" / self.work_id
        self.path = self.directory / "work.json"

    def read(self):
        if not self.path.exists() and (self.project.state / "goals" / self.work_id / "goal.json").exists():
            raise ValueError("format-2 goal found. Use migrate-work with the same work ID after stopping the old runner")
        data = read_json(self.path)
        if data.get("schema_version") != 3 or type(data["schema_version"]) is not int:
            raise ValueError("incompatible work item format, expected schema_version 3")
        if (
            data.get("work_id") != self.work_id
            or data.get("project") != str(self.project.root)
            or (self.host is not None and data.get("host") != self.host.name)
            or type(data.get("revision")) is not int
            or data.get("current_stage") not in data.get("stages", {})
        ):
            raise ValueError("goal, project, host or stage mismatch")
        if self.host is None:
            record = data["assignments"].get(self.actor)
            expected_key = record.get("member_key_digest", "") if record else ""
            actual_key = hashlib.sha256(self.member_key.encode()).hexdigest()
            if not hmac.compare_digest(expected_key, actual_key):
                raise ValueError("member key does not match the assignment")
        return data

    def load(self):
        data = self.read()
        host = self.host if self.host is not None else MemberEnvironment(self.project, data)
        return WorkItem(self, data, host=host)

    @contextmanager
    def locked(self, goal):
        # Hashing, driver evaluation and copying happen outside the critical section.
        with (self.directory / "goal.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.read()["revision"] != goal.base_revision:
                raise ConcurrentChange
            goal.artifacts.files.verify()
            yield

    def write(self, goal):
        driver = goal.architecture.driver
        stage = goal.stage
        goal.instance_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Immutable instance snapshots ensure a torn commit can never expose half a board update.
        if driver.state != goal.previous_state:
            snapshot = f"r{goal.data['revision']}.json"
            write_json(goal.instance_directory / snapshot, driver.state)
            stage["snapshot"] = snapshot
        write_json(self.path, goal.data)

    def commit(self, goal):
        with self.locked(goal):
            if goal.data["revision"] != goal.base_revision:
                self.write(goal)
            if self.resuming:
                self.clean_interrupted_writes(goal.data)

    def clean_interrupted_writes(self, data):
        # Only generated instance names and uncommitted snapshot files are ours to remove.
        instances = {s["instance_id"] for s in data["stages"].values()}
        for folder in (self.directory / "architecture").glob("org-*"):
            if folder.is_symlink() or not re.fullmatch(r"org-[0-9a-f]{32}", folder.name):
                continue
            if folder.name not in instances:
                shutil.rmtree(folder)
                continue
            for path in folder.iterdir():
                match = re.fullmatch(r"r([0-9]+)[.]json", path.name)
                if match and int(match.group(1)) > data["revision"]:
                    path.unlink()
                elif re.fullmatch(r"[.]r[0-9]+[.]json[.][a-z0-9_]{8}", path.name):
                    path.unlink()
        for path in self.directory.glob(".work.json.????????"):
            path.unlink()


class WorkItem:
    def __init__(self, store, data, model=None, *, host=None):
        self.store = store
        self.host = store.host if host is None else host
        self.data = data
        self.directory = store.directory
        self.base_revision = data["revision"]
        self.initial_stage = data["current_stage"]
        self.assignment = None
        if store.actor != "main":
            self.assignment = data["assignments"].get(store.actor)
            if not self.assignment or self.assignment["status"] != "bound":
                raise ValueError("unknown or inactive assignment. Use context --wait-bound 15 while binding")
            if self.assignment["stage"] != data["current_stage"]:
                raise ValueError("inactive stage")
        self.actor = {"id": store.actor, "identity": self.assignment["identity"] if self.assignment else "main"}
        self.observation = self.host.identity()
        self.check_actor()
        self.artifacts = Artifacts(self)
        self.attach(data["stages"][data["current_stage"]], model)

    def attach(self, stage, model=None):
        self.stage = stage
        self.architecture = model or self.store.load_model(stage["architecture"], settings=deepcopy(stage["settings"]))
        if self.architecture.version != stage["version"]:
            raise ValueError("bound architecture version changed")
        driver = self.architecture.driver
        self.instance_directory = self.directory / "architecture" / identifier(stage["instance_id"])
        driver.actor_id = self.actor["id"]
        driver.current = lambda refs: not self.artifacts.stale(refs)
        driver.current_evidence = lambda evidence: self.valid_evidence(evidence, self.accepted())
        driver.state = read_json(self.instance_directory / stage["snapshot"]) if stage["snapshot"] else {}
        self.previous_state = deepcopy(driver.state)
        self.policy_driver()

    def policy_driver(self):
        driver = self.architecture.driver
        driver.goal = deepcopy({key: self.data[key] for key in DRIVER_GOAL_FIELDS})
        driver.goal["current_stage"] = self.stage["id"]
        driver.goal["assignments"] = {
            key: driver_assignment(record, self.architecture.api) for key, record in self.data["assignments"].items()
        }
        if self.architecture.api == 2:
            driver.goal["goal_id"] = driver.goal["work_id"]
        return driver

    def check_actor(self):
        observed = self.observation
        session = observed.get("session_id")
        thread = observed.get("thread_id")
        self.hint = None
        for key, record in self.data["assignments"].items():
            if (
                record["status"] == "bound"
                and thread
                and record.get("thread_id") == thread
                and key != self.store.actor
            ):
                self.hint = f"check actor, this thread was reported as --as {key}"
        if not observed.get("verified"):
            return
        if not session:
            raise ValueError("verified host identity needs a session_id")
        if not self.assignment:
            for key, record in self.data["assignments"].items():
                if session == record.get("session_id"):
                    raise ValueError(f"bound host session must use --as {key}")
            saved = self.data["main_history"][-1]
            if (
                saved.get("verified")
                and saved.get("session_id") != session
                and not (self.store.resuming and observed.get("takeover"))
            ):
                raise ValueError("host must attest the new main session for resume")

    def check_revision(self):
        if self.store.revision is not None and self.store.revision != self.base_revision:
            raise ValueError(f"stale goal revision, current: {self.base_revision}")

    def replay(self, request_id, action, payload):
        if not request_id:
            self.check_revision()
            return None
        requests = (
            self.data.get("member_requests", {}).get(self.actor["id"], {})
            if self.assignment else self.data["requests"]
        )
        saved = requests.get(nonempty(request_id))
        if saved:
            if (
                saved["actor"] != self.actor["id"]
                or saved["action"] != action
                or saved["signature"] != signature(payload)
            ):
                raise ValueError("conflicting request ID or content")
            return saved
        self.check_revision()
        return None

    def remember(self, request_id, action, payload, result):
        if request_id:
            requests = self.data["requests"]
            if self.assignment:
                requests = self.data.setdefault("member_requests", {}).setdefault(self.actor["id"], {})
            requests[nonempty(request_id)] = {
                "action": action,
                "actor": self.actor["id"],
                "stage": self.initial_stage,
                "signature": signature(payload),
                "revision": self.data["revision"],
                "result": result,
            }

    def response(self, **result):
        envelope = {k: self.data[k] for k in ("work_id", "revision", "status", "current_stage")}
        if self.hint:
            envelope["identity_hint"] = self.hint
        return {**envelope, **result}

    def changed(self, event, **details):
        self.data["revision"] = self.base_revision + 1
        driver = self.policy_driver()
        driver.observe(event, driver.goal, deepcopy({**details, "actor": self.actor["id"]}))

    def remaining_capacity(self, field):
        reported = [value for value in (self.observation.get(field), self.store.capacity.get(field)) if value is not None]
        if any(type(value) is not int or value < 0 for value in reported):
            raise ValueError(f"{field} must be a nonnegative count")
        return min(reported, default=None)

    def authorize(self, action, **details):
        status = self.data["status"]
        recovery = action in ("control", "receive", "resume", "cancel")
        if status in ("complete", "cancelled") or (status != "active" and not recovery):
            raise ValueError(f"goal is {status}")
        if action == "delegate":
            self.host.require("delegation")
            for key in ("remaining_slots", "remaining_depth"):
                if self.remaining_capacity(key) == 0:
                    raise ValueError(f"host reports zero {key}")
        if self.assignment:
            if action == "publish" and not self.assignment["output_dir"]:
                raise ValueError("read-only assignment")
            if not recovery and self.artifacts.stale(self.artifacts.active_inputs(self.assignment)):
                raise ValueError("assignment inputs are stale")
        permission = "manage" if action in ("cancel", "resume") else action
        driver = self.policy_driver()
        policy_details = deepcopy(details)
        if "assignment" in policy_details:
            policy_details["assignment"].pop("member_key_digest", None)
        self.architecture.authorize(permission, self.actor.copy(), driver.goal, **policy_details)

    def context(self, brief=False):
        model, data = self.architecture, self.data
        driver = self.policy_driver()
        identity = self.actor["identity"]
        actions = list(model.permissions.get(identity, []))
        if self.assignment and not self.assignment["output_dir"] and "publish" in actions:
            actions.remove("publish")
        handlers = list(driver.commands()) if "command" in actions else []
        if "command" in actions and not handlers:
            actions.remove("command")
        reason = None
        if "delegate" in actions:
            try:
                self.authorize("delegate", preview=True)
            except ValueError as error:
                reason = str(error)
                actions.remove("delegate")
        else:
            reason = "delegation outside current permissions"
        recovering = data["status"] in ("blocked", "cancelling")
        if data["status"] != "active":
            actions = [a for a in actions if recovering and a in ("control", "receive", "manage")]
        available = self.available_commands(actions)
        if recovering:
            available = [cmd for cmd in available if cmd in ("cancel", "resume", "session", "withdraw", "handoff")]
        if "control" not in self.host.allowed and "session" in available:
            available.remove("session")
        result = {
            "actor": self.actor,
            "actions": available,
            "required_features": self.stage["features"],
            "goal_requirements": data["requirements"],
            "stage_requirements": self.stage.get("stage_requirements", []),
            "architecture": {k: self.stage[k] for k in ("version", "chosen_by", "instance_id", "reason")},
            "roles": list(model.roles) if "delegate" in actions else [],
            "commands": handlers if "command" in actions else [],
            "delegation": {
                **driver.limits(driver.goal),
                "allowed": "delegate" in actions,
                "reason": reason,
                "remaining_depth": self.remaining_capacity("remaining_depth"),
                "remaining_slots": self.remaining_capacity("remaining_slots"),
            },
            "constraints": data["constraints"],
        }
        result["architecture"]["id"] = model.name
        if result["roles"]:
            constraints = {}
            for role in result["roles"]:
                description = driver.describe_role(role, model.identity(role))
                if description:
                    constraints[role] = description
            result["role_constraints"] = constraints
        if "publish" in actions:
            result["example"] = "publish rank_data ranks.csv --format csv/v1 --source input@1"
        if self.assignment:
            request = self.assignment
            result.update(
                {
                    k: request[k]
                    for k in (
                        "role",
                        "responsibility",
                        "question",
                        "constraints",
                        "inputs",
                        "output_dir",
                        "coordination",
                        "supersede",
                    )
                }
            )
            result["stale"] = self.artifacts.stale(self.artifacts.active_inputs(request))
            result["produced"] = {
                key: item["path"]
                for key, item in self.artifacts.items.items()
                if key not in request["inputs"] and self.artifacts.visible(item)
            }
            path = model.role_file(request["role"])
        else:
            result.update(
                workspace=data["workspace"],
                current=data["latest"],
                expected=data["expected"],
                delivery_dir=data["delivery_dir"],
            )
            path = model.main
        if not brief:
            result.update(
                **self.host.describe(),
                acceptance=data["acceptance"],
                outcome=data["outcome"],
                instructions=path.read_text(encoding="utf-8") if path else "",
            )
        return result

    def acceptance(self, phase, deliver, accepted, pending, delivery_ids=()):
        driver = self.policy_driver()
        before = deepcopy(driver.state)
        decision = deepcopy(driver.acceptance(
            driver.goal, accepted.copy(), list(deliver), phase=phase, delivery_ids=list(delivery_ids),
        ))
        if driver.state != before:
            raise ValueError("architecture acceptance must be read-only")
        if not isinstance(decision, dict) or decision.keys() - {"gaps", "evidence", "versions", "receipts", "close"}:
            raise ValueError("invalid architecture acceptance decision")
        gaps = list(names(decision.get("gaps", []), "acceptance gaps"))
        receipts = names(decision.get("receipts", []), "accepted receipt IDs")
        if missing := set(receipts) - accepted:
            gaps.append(f"require current accepted receipts: {sorted(missing)}")
        versions = names(decision.get("versions", deliver), "accepted versions")
        if rejected := set(deliver) - set(versions):
            gaps.append(f"architecture did not accept versions: {sorted(rejected)}")
        for ref in set(versions) - set(deliver):
            try:
                self.artifacts.require(ref)
            except ValueError as error:
                gaps.append(str(error))
        evidence = decision.get("evidence")
        if evidence is not None and (
            not isinstance(evidence, list) or any(type(revision) is not int for revision in evidence)
        ):
            raise ValueError("acceptance evidence must contain evidence revisions")
        if evidence is not None:
            valid = {item["revision"] for item in self.data["evidence"] if self.valid_evidence(item, accepted)}
            if absent := set(evidence) - valid:
                gaps.append(f"require current evidence revisions: {sorted(absent)}")
        close = decision.get("close", {})
        if not isinstance(close, dict) or set(close) - pending.keys():
            raise ValueError("acceptance may close only current pending assignments")
        close = {key: nonempty(reason) for key, reason in close.items()}
        if phase == "delivery" and close:
            raise ValueError("delivery cannot close assignments")
        if phase != "delivery":
            blocking = pending.keys() - close.keys()
            if blocking:
                gaps.append(f"close pending assignments: {sorted(blocking)}")
        if any(self.data["assignments"][key]["stage"] != self.stage["id"] for key in close):
            raise ValueError("acceptance may close only assignments from the current stage")
        return {"gaps": gaps, "evidence": evidence, "versions": versions, "receipts": receipts, "close": close}

    def close_assignments(self, close):
        assignments = self.data["assignments"]

        def depth(key):
            level = 0
            while key in assignments:
                key = assignments[key]["parent"]
                level += 1
            return level

        for key in sorted(close, key=depth, reverse=True):
            item = assignments[key]
            item.update(status="withdrawn", reason=close[key], closed_revision=self.base_revision + 1)
            if item.get("session_id"):
                item["host_cleanup"] = "pending"

    @staticmethod
    def available_commands(permissions):
        commands = {
            "workspace": ["work"],
            "command": ["coord"],
            "receive": ["handoff"],
            "control": ["session", "withdraw"],
            "manage": ["add-input", "decide", "block", "cancel", "evidence", "resume"],
        }
        return [command for permission in permissions for command in commands.get(permission, [permission])]

    def accepted(self):
        accepted = set()
        for key, item in self.data["assignments"].items():
            if item["status"] != "returned" or item["reply"]["verdict"] != "accepted":
                continue
            refs = item["reply"]["artifacts"]
            if refs:
                if any(
                    not self.artifacts.stale([ref]) and self.artifacts.received(self.artifacts.items[ref])
                    for ref in refs
                ):
                    accepted.add(key)
            elif not any(a["actor"] == key for a in self.artifacts.items.values()) and not self.artifacts.stale(
                item["inputs"]
            ):
                accepted.add(key)
        return accepted

    def evidence_refs(self, item):
        if item["refs"] or not item["receipt"]:
            return item["refs"]
        record = self.data["assignments"][item["receipt"]]
        return list(record["reply"]["artifacts"])

    def valid_evidence(self, item, accepted):
        if item["receipt"]:
            record = self.data["assignments"][item["receipt"]]
            if item["receipt"] not in accepted:
                return False
            outputs = record["reply"]["artifacts"]
            scoped = item["refs"] and set(item["refs"]) <= outputs.keys()
            if not scoped and self.artifacts.stale([*self.artifacts.active_inputs(record), *outputs]):
                return False
        refs = self.evidence_refs(item)
        return not self.artifacts.stale(refs) and all(self.artifacts.received(self.artifacts.items[key]) for key in refs)

    def diagnostics(self):
        pending = {
            key: a.get("session_id")
            for key, a in self.data["assignments"].items()
            if a["status"] in ("prepared", "bound")
        }
        deliveries = [key for key, item in self.data["deliveries"].items() if item["status"] == "pending"]
        return {
            "issues": [],
            "pending_assignments": pending,
            "pending_host_cleanup": {
                key: a["session_id"] for key, a in self.data["assignments"].items()
                if a.get("host_cleanup") == "pending"
            },
            "pending_deliveries": deliveries,
            "stale": [ref for ref in self.artifacts.latest.values() if self.artifacts.stale([ref])],
        }

    def content_gaps(self, deliver, *, pending=None, report=None, accepted=None, decision=None, batch=False):
        if report is None:
            report = self.diagnostics()
        gaps = list(report["issues"])
        if self.data["status"] != "active":
            gaps.append(f"goal is {self.data['status']}")
        if not batch and set(report["pending_deliveries"]) - {pending}:
            gaps.append("resume the pending delivery")
        stale = [ref for ref in report["stale"] if self.artifacts.items[ref]["original"]]
        if stale:
            gaps.append(f"update changed original inputs: {stale}")
        if len(deliver) != len(set(deliver)):
            gaps.append("duplicate delivery version")
        missing = set(self.data["expected"]) - {ref.partition("@")[0] for ref in deliver} if not batch else set()
        if missing:
            gaps.append(f"select expected deliverables: {sorted(missing)}")
        if not deliver and (
            self.data["delivery_dir"]
            or any(not item["original"] and self.artifacts.in_stage(item) for item in self.artifacts.items.values())
        ):
            gaps.append("select file versions with --deliver")
        for ref in deliver:
            try:
                self.artifacts.require(ref)
            except ValueError as error:
                gaps.append(str(error))
        if accepted is None:
            accepted = self.accepted()
        if decision is None:
            decision = self.acceptance("delivery" if batch else "finish", deliver, accepted, report["pending_assignments"])
        valid = [e for e in self.data["evidence"] if self.valid_evidence(e, accepted)]
        if decision["evidence"] is not None:
            valid = [e for e in valid if e["revision"] in decision["evidence"]]
        for criterion in self.data["acceptance"] if not batch else ():
            if not any(e["criterion"] == criterion for e in valid):
                gaps.append(f"add current evidence for: {criterion}")
        uncovered = set(deliver) - {ref for item in valid for ref in self.evidence_refs(item)}
        if uncovered:
            gaps.append(f"add evidence for versions: {sorted(uncovered)}")
        gaps.extend(decision["gaps"])
        return distinct(gaps)
