"""Compose an architecture's view, forms and formal operations."""

from contextlib import contextmanager
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from .delivery import resolve_sources
from .views import project
from ..catalog.schema import RESERVED, active_intelligence
from .participation import Participation, RECIPIENT, resolve
from .tasks import CONTROLS, change_claim, synchronize
from ..extensions import Context
from ..interaction import forms, page, repair, size, validate
from ..interaction.advice import help_detail, suggestions
from ..interaction.guidance import participation_hint
from ..kernel.contracts import contract
from ..kernel.errors import DeclarationError, InvalidRequest, RevisionConflict
from ..kernel.idempotency import signature
from ..kernel.payload import check_payload
from ..kernel.values import plain

RECORD = contract({"name": {"type": "string", "minLength": 1}, "value": {},
                   "version": {"type": "integer", "minimum": 1, "required": False}})
DEFAULT_FINISH = contract({"result": {}})
PROOF_FIELDS = {"proof", "statement", "certificate", "attestation"}


@contextmanager
def workspace(directory, check):
    """A preview gets a private replica, including extension-owned files."""
    if check:
        with TemporaryDirectory() as tmp:
            preview = Path(tmp) / "data"
            if directory.exists():
                copytree(directory, preview)
            else:
                preview.mkdir()
            yield preview
    else:
        directory.mkdir(parents=True, exist_ok=True)
        yield directory


class Session:
    def __init__(self, doc, extension, directory, *, check=False, actor=None):
        self.doc = doc
        self.definition = doc["definition"]
        self.access = Participation(doc, actor) if "participation" in self.definition else None
        self.extension = extension
        self.directory = directory
        self.mode = "trial" if doc["id"].startswith("t-") else "live"
        if check:
            self.mode = "preview"
        self.fields = {}
        self.intelligence = {}
        self.observed_revision = None
        self.bindings = {}
        self.view_entry = None
        self.signals = {}

    def context(self, *, writable=False, **kwargs):
        doc = self.doc
        return Context(doc["id"], self.directory, plain(doc["inputs"]), plain(self.definition),
                       doc["state"] if writable else plain(doc["state"]), plain(doc["records"]),
                       doc["revision"], self.mode, phase=doc.get("phase"),
                       actor=plain(self.access.actor) if self.access else None,
                       task=plain(self.access.task) if self.access else None, tasks=plain(doc.get("tasks", {})),
                       observed_revision=self.observed_revision, delivery=plain(doc["sealed"]), **kwargs)

    def sync_tasks(self):
        if not self.access or not self.access.tasks:
            return
        if self.doc["sealed"] is not None:
            self.doc["tasks"] = {}
            return
        dynamic = {}
        if "tasks" in self.extension.methods:
            # Task continuity is an instance fact, independent of the current reader.
            neutral = Session(self.doc, self.extension, self.directory, check=self.mode == "preview")
            dynamic = self.extension.call("tasks", neutral.context())
        synchronize(self.doc, dynamic)

    def start(self):
        if self.extension.methods:
            with workspace(self.directory, self.mode == "preview") as directory:
                self.directory = directory
                self.extension.call("initialize", self.context(writable=True, request_id=self.doc["id"]))
                self.doc["state"] = plain(self.doc["state"])
                self.sync_tasks()
                return self.view(full=True)
        self.sync_tasks()
        return self.view(full=True)

    @property
    def phase(self):
        if "flow" in self.definition:
            return self.definition["flow"]["states"][self.doc["phase"]]
        return None

    def observe(self, **query):
        self.intelligence = {}
        self.bindings = {}
        self.observed_revision = None
        view = self.extension.call("observe", self.context(**query)) if "observe" in self.extension.methods else {}
        if query.get("ref"):
            return view, {}
        signals = view.pop("signals", {})
        if not isinstance(signals, dict) or any(not isinstance(params, dict) for params in signals.values()):
            raise DeclarationError("observe.signals requires a map of parameter objects", owner="architecture")
        self.signals = signals
        can_finish = view.pop("can_finish", True)
        if type(can_finish) is not bool:
            raise DeclarationError("observe.can_finish requires a boolean")
        phase = self.phase
        if phase is None:
            declared = view.pop("actions", {})
            if not isinstance(declared, dict) or (declared and "act" not in self.extension.methods):
                raise DeclarationError("observe.actions requires an action map and act(ctx)")
            operations = {}
            for name, fields in declared.items():
                if not name.strip() or name in RESERVED:
                    raise DeclarationError(f"invalid or reserved action: {name}")
                operations[name] = contract(fields)
        else:
            # Flow owns the forms. An observer can narrow, never expand, its current menu.
            actions = phase["actions"]
            enabled = actions.keys()
            if "actions" in view:
                subset = view.pop("actions")
                if not isinstance(subset, dict) or any(k not in actions or v != {} for k, v in subset.items()):
                    raise DeclarationError("with flow, observe.actions must map current action names to {}")
                enabled = subset.keys()
            operations = {name: actions[name]["fields"] for name in enabled}
            can_finish = can_finish and phase["can_finish"]
        if self.definition["records"]:
            operations["record"] = RECORD
        if can_finish:
            finish = self.definition.get("finish", DEFAULT_FINISH)
            operations["finish"] = {name: spec for name, spec in finish.items() if "from" not in spec}
        self.bind_intelligence(view.pop("intelligence", {}), operations)
        if self.access:
            self.access.filter(operations)
        return view, operations

    def binding(self, name, fields, item, revision):
        basis = [self.doc["id"], self.doc.get("phase"), name, fields, item]
        if "context" not in item:
            basis.append(self.doc["revision"])
        if item.get("references"):
            return f"{revision}." + signature("intelligence", [basis, revision])[:16]
        return signature("intelligence", basis)[:16]

    def bind_intelligence(self, dynamic, operations):
        try:
            items = active_intelligence(self.definition.get("intelligence", {}), dynamic, operations)
        except InvalidRequest as error:
            raise DeclarationError(str(error)) from error
        self.intelligence = items
        for name, item in items.items():
            fields = operations[name]
            # Bind the actual question and its materials, not unrelated writes.
            self.bindings[name] = self.binding(name, fields, item, self.doc["revision"])

    def gaps(self, **kwargs):
        gaps = self.extension.call("evaluate", self.context(**kwargs))
        if self.phase is None or self.phase["can_finish"]:
            gaps.extend(resolve_sources(self.doc)[1])
        return gaps

    def check_delivery(self, **kwargs):
        gaps = self.gaps(**kwargs)
        if gaps:
            if size(gaps) > 1000:
                raise InvalidRequest("请先核实交付缺口", code="finish.incomplete", owner="architecture", ref="gaps",
                                     gaps=[gap[:180] for gap in gaps[:5]], gap_count=len(gaps))
            raise InvalidRequest("请先核实交付缺口", code="finish.incomplete", owner="architecture", gaps=gaps)

    def detail(self, ref, since, offset, limit):
        doc = self.doc
        if ref.startswith("help/"):
            return help_detail(ref, doc)
        if ref == "original":
            if self.mode == "trial":
                raise InvalidRequest("试跑请使用行为视图", code="reference.unknown", field="ref")
            return doc["bundle"]["original"]
        if ref in doc["bundle"]["guides"]:
            return doc["bundle"]["guides"][ref]
        if ref in ("definition", "inputs"):
            return doc[ref]
        if ref == "records":
            return page(doc["records"], offset, limit)
        if ref.startswith("record/") and ref[7:] in doc["records"]:
            return doc["records"][ref[7:]]
        if ref == "events":
            events = {k: v for k, v in doc["events"].items() if int(k) > (since or 0)}
            result = page(events, offset, limit)
            for revision, event in result["items"].items():
                if "proof" in event:
                    row = {k: v for k, v in event.items() if k not in PROOF_FIELDS}
                    result["items"][revision] = {**row, "proof_ref": "proof/" + revision}
            return result
        if self.access and ref == "actor":
            return self.access.actor
        if self.access and ref.startswith("proof/"):
            event = doc["events"].get(ref[6:], {})
            if "proof" not in event:
                raise InvalidRequest("该修订没有署名证明", code="reference.unknown", field="ref", ref=ref)
            return {k: v for k, v in event.items() if k in PROOF_FIELDS or k == "actor"}
        if self.access and ref == "tasks":
            tasks = page(doc.get("tasks", {}), offset, limit)
            tasks["items"] = {key: {**row, "actions": self.access.tasks[row["task"]]["actions"]}
                              for key, row in tasks["items"].items()}
            return tasks
        if ref == "delivery_sources":
            return resolve_sources(doc)[0]
        if ref == "gaps":
            return self.gaps()
        if ref == "observation" or "observe" in self.extension.methods:
            view, _ = self.observe(ref=None if ref == "observation" else ref, since=since,
                                   offset=offset, limit=limit)
            return view
        raise InvalidRequest("unknown reference", code="reference.unknown", field="ref", ref=ref)

    def _menu(self, result, operations, ref, offset, limit):
        expanded = ref and ref.startswith("action/")
        if self.access:
            routes = self.access.menu(operations, result, handoff=ref == "handoff", offset=0 if expanded else offset,
                                      limit=len(self.doc.get("tasks", {})) if expanded else limit)
        else:
            routes = {name: [name, None] for name in operations}
        if expanded:
            label = ref[7:]
            if label not in routes:
                if label == "finish":
                    self.check_delivery()
                raise InvalidRequest("unknown action reference", code="reference.unknown", field="ref", ref=ref)
            routes = {label: routes[label]}
        fields, questions = {}, {}
        for label, (name, task_id) in routes.items():
            if task_id and name in CONTROLS:
                fields[label] = RECIPIENT if name == "@transfer" else {}
            else:
                fields[label] = operations[name]
                if name in self.intelligence:
                    questions[label] = self.intelligence[name]
        result.update(forms(fields, compact=not expanded, intelligence=questions))
        for label, (name, _) in routes.items():
            card = result["actions"][label]
            hints = list(suggestions(self.doc, name, self.signals, fields[label]))
            if hints:
                card["hints"] = hints
                if expanded:
                    card["help"] = [help_detail(hint["help_ref"], self.doc) for hint in hints]
            if name == "finish":
                sources, _ = resolve_sources(self.doc)
                if sources:
                    if not fields[label]:
                        card["fields"] = {}
                    if not expanded and size(sources) > 900:
                        card["sources_ref"] = "delivery_sources"
                    else:
                        card["sources"] = sources
        participation_hint(result)
        return routes, fields

    def view(self, *, full=False, ref=None, since=None, offset=0, limit=20, previous=None):
        doc = self.doc
        result = {"instance_id": doc["id"], "revision": doc["revision"]}
        if "phase" in doc:
            result["phase"] = doc["phase"]
        menu_page = self.access and ref in ("handoff", "menu")
        if ref and not (menu_page or ref.startswith("action/")):
            return {**result, "ref": ref, "detail": self.detail(ref, since, offset, limit)}
        if doc["sealed"] is not None:
            if ref:
                raise InvalidRequest("实例已封存", code="instance.sealed")
            return {**result, "completed": True, "delivery": doc["sealed"]}
        if ref:
            result["ref"] = ref
        view, operations = self.observe(since=since, offset=offset, limit=limit)
        if "finish" in operations:
            operations = {"finish": operations["finish"], **operations}
        routes, fields = self._menu(result, operations, ref, offset, limit)
        if ref:
            self.view_entry = project(result, self.bindings, None, routes=routes, access=self.access, fields=fields, partial=True)
            return result
        indirect = size(view) > 2500
        if previous and ("observation_ref" in previous) != indirect:
            full = True
            previous = None
        if full:
            result.update(goal=self.definition["goal"], definition_id=doc["definition_id"])
            if "guidance_version" in doc:
                result["guidance_version"] = doc["guidance_version"]
            if doc["inputs"]:
                result["inputs"] = doc["inputs"] if size(doc["inputs"]) <= 1200 else {"ref": "inputs"}
            instructions = self.definition["rules"]
            if instructions:
                result["rules"] = instructions
            if doc["bundle"]["guides"]:
                result["guides"] = list(doc["bundle"]["guides"])
            if "phase" in doc and doc["events"]:
                result["events_ref"] = "events"
            if doc["records"]:
                result["records"] = (doc["records"] if size(doc["records"]) <= 1200
                                     else {"ref": "records", "count": len(doc["records"])})
        if since is not None:
            result["changes"] = self.detail("events", since, offset, limit)
        if indirect:
            result["observation_ref"] = "observation"
        elif view:
            result["observation"] = view
        gaps = self.gaps()
        if gaps:
            result["gaps"] = gaps if size(gaps) <= 1000 else {"ref": "gaps", "count": len(gaps)}
        self.view_entry = project(result, self.bindings, previous, partial=since is not None,
                                  routes=routes, access=self.access, fields=fields, sources=(view, gaps))
        return result

    def maintenance(self):
        fields = self.extension.call("maintenance", self.context())
        if fields and "act" not in self.extension.methods:
            raise DeclarationError("maintenance requires act(ctx)")
        if any(not name.strip() or name in RESERVED for name in fields):
            raise DeclarationError("invalid maintenance operation")
        return {name: contract(spec) for name, spec in fields.items()}

    def prepare(self, label, values, *, maintenance=False, baseline=None):
        action, task_id = label, None
        if not maintenance:
            action, task_id, values = resolve(baseline, label, values)
            if task_id:
                row = self.doc.get("tasks", {}).get(task_id)
                if not row or signature("task", row) != baseline["tasks"][task_id]:
                    raise InvalidRequest("任务或领取已变化，请核对当前持有人", field="action", code="claim.stale")
        operations = self.maintenance() if maintenance else self.observe()[1]
        if self.access:
            self.access.authorize(action, baseline, maintenance)
        if action not in operations:
            if not maintenance and action == "finish":
                self.check_delivery()
            raise InvalidRequest("action unavailable", field="action", code="action.unavailable",
                                 action=label)
        if not maintenance and label not in baseline["routes"]:
            raise InvalidRequest("请从所见菜单选择操作", field="action", code="action.unavailable")
        self.fields = operations[action]
        if action == "finish" and baseline["revision"] != self.doc["revision"]:
            raise InvalidRequest("封存需要含 finish 的当前视图，请核实最新成果", code="intelligence.stale",
                                 field="view_id", category="revision_conflict", current=self.doc["revision"])
        if not maintenance and (self.doc.get("phase") != baseline["phase"] or
                                not (self.access and action in CONTROLS) and
                                baseline["fields"][label] != signature("field", self.fields)[:16]):
            raise InvalidRequest("操作阶段或表单已变化，请重新核对", code="action.unavailable", field="action")
        if action in self.intelligence:
            item = self.intelligence[action]
            token = baseline["bindings"].get(action) if baseline else None
            expected = self.bindings[action]
            if item.get("references") and baseline:
                self.observed_revision = baseline["revision"]
                expected = self.binding(action, self.fields, item, self.observed_revision)
            if token != expected:
                raise InvalidRequest("判断依据已经变化，请重新核对", code="intelligence.stale",
                                     ref="action/" + label, category="revision_conflict",
                                     current=item.get("context") if size(item.get("context")) <= 1200 else None)
        try:
            parsed = validate(self.fields, values)
        except InvalidRequest as error:
            if action not in CONTROLS and action != "record" and (action != "finish" or "finish" in self.definition):
                error.violation["owner"] = "architecture"
            raise
        if self.access:
            self.access.select(action, task_id, baseline)
        if action == "finish":
            sources, _ = resolve_sources(self.doc)
            parsed.update({name: data["value"] for name, data in sources.items()})
        check_payload(parsed, "values")
        return action, parsed

    def repair(self, error, values):
        if error.field and error.field.split(".")[0].split("[")[0] in self.fields:
            repair(error, self.fields, values)

    def external(self, action):
        if self.access and action in CONTROLS:
            return False
        return "act" in self.extension.methods and action not in RESERVED

    def apply(self, action, values, key, *, maintenance=False):
        doc = self.doc
        if self.access and action in CONTROLS:
            return change_claim(doc, self.access.actor, action, values)
        if action == "record":
            name = values["name"]
            if not name.strip():
                raise InvalidRequest("empty record name", field="name")
            existing = doc["records"].get(name, {})
            current = existing.get("version")
            if current != values.get("version"):
                raise RevisionConflict(values.get("version"), current, field="version", ref="record/" + name)
            row = {"version": (current or 0) + 1, "value": values["value"]}
            doc["records"][name] = row
            return {"name": name, **row}
        if action == "finish":
            self.check_delivery(action=action, values=plain(values), request_id=key)
            doc["sealed"] = values
            return {}
        result = {}
        if self.external(action):
            # A rejected draft must never appear in the recovery view.
            ctx = self.context(action=action, values=plain(values), request_id=key)
            result = self.extension.call("act", ctx)
            doc["state"] = plain(ctx.state)
        if self.phase is not None and not maintenance:
            doc["phase"] = self.phase["actions"][action]["to"]
        return result
