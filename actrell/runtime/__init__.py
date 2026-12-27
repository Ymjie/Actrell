"""Project boundary for architecture discovery and immutable instance bindings."""

from pathlib import Path
from shutil import rmtree

from ..catalog import Catalog
from ..catalog.definitions import build, record
from ..catalog.project import ProjectLibrary, declaration
from ..catalog.schema import capabilities, flow_diagnostics
from ..catalog.reviews import METRICS, USABILITY, approved, behavior as behavior_view, checked_report
from .extension import check_syntax
from .identity import authenticate, issuers
from .instance import Instance
from ..interaction import repair, validate
from ..interaction.forms import form
from ..interaction.guidance import AUTHORIZE, PREVIEW, VERBATIM, generation
from ..kernel.contracts import ExecutionOptions
from ..kernel.errors import InvalidRequest
from ..kernel.payload import check_payload
from ..kernel.storage import PROJECT_DIR, check_id, new_snapshot
from ..kernel.values import plain
from .project import load_config
from .session import Session
from ..storage.registry import select_backend
from .trials import Trial, list_trials
from .views import remember


class Runtime:
    def __init__(self, root=".", *, config=None, storage=None):
        self.root = Path(root).resolve()
        self.catalog = Catalog(ProjectLibrary(self.root))
        self.config = load_config(self.root, config)
        if storage is None:
            backend, storage = select_backend(self.root, self.config["storage"])
            self.config["storage"]["backend"] = backend
        self._storage = storage

    def configuration(self):
        _, diagnostics = self.catalog.scan()
        return {**plain(self.config), "home": str(self.catalog.home), "project": str(self.root),
                "libraries": {name: str(path) for name, path in self.catalog.roots.items()},
                "diagnostics": diagnostics}

    def architectures(self, name=None, *, ref=None):
        if name is None:
            return self.catalog.listing(self.catalog.trust)
        return self.catalog.describe(name, ref)

    def trust(self, name=None, *, version=None, revoke=False):
        trust = self.catalog.trust
        if name is None:
            if revoke or version is not None:
                raise InvalidRequest("missing architecture", field="name")
            return {"trusted": trust.records()}
        if revoke and "/" in name:
            return trust.update(name, version, True)
        try:
            source = self.catalog.resolve(name)
        except InvalidRequest as error:
            if error.code == "architecture.missing" and self._snapshot_exists(name, version):
                return trust.update(name, version)
            raise
        if not revoke and source.version != version:
            if self._snapshot_exists(source.qualified_name, version):
                return trust.update(source.qualified_name, version)
            raise InvalidRequest("architecture version mismatch", field="version",
                                 category="revision_conflict", current=source.version)
        return trust.update(source.qualified_name, version, revoke)

    def _snapshot_exists(self, name, version):
        identity = {"name": name, "version": version}
        return (any(row["architecture"] == identity for row in self.instances()) or
                any(row["architecture"] == identity for row in self.trials()))

    def definitions(self, name, *, ref=None, select=None, expected_revision=None,
                    diff=None, export=None, output=None, overwrite=None,
                    behavior=None, review=None, report=None):
        store = self.catalog.store(name)
        history = store.selections()
        if sum(arg is not None for arg in (ref, select, diff, export, behavior, review)) > 1:
            raise InvalidRequest("conflicting definition operations")
        if (review is None) != (report is None):
            raise InvalidRequest("use --review ID with --report -", field="report")
        if expected_revision is not None and select is None:
            raise InvalidRequest("expected selection", field="expected_revision")
        if export is None and (output is not None or overwrite is not None):
            raise InvalidRequest("expected export", field="output")
        if behavior is not None:
            item = store.get(behavior)
            trials = [row for row in self.trials() if row["definition_id"] == behavior and
                      row["architecture"]["name"] == store.source.qualified_name]
            executed = {action for row in trials for action in row["performed"]}
            declared = set(item["definition"].get("intelligence", {}))
            result = {"definition_id": behavior, "behavior": behavior_view(item["definition"]),
                      "usability": {**USABILITY, "cost": list(METRICS)},
                      "trial_start": {"name": store.source.qualified_name, "definition_id": behavior, "trial": True},
                      "trials": trials, "untested_intelligence": sorted(declared - executed)}
        elif review is not None:
            item = store.get(review)
            report = checked_report(store.source, item, report)
            evidence = []
            for key in report["trials"]:
                summary = Trial(self.catalog.home, key).summary()
                if summary["definition_id"] != review or summary["architecture"]["name"] != store.source.qualified_name:
                    raise InvalidRequest("需要当前候选的试跑", field="trials", ref=key)
                evidence.append({k: summary[k] for k in ("trial_id", "definition_id", "revision", "completed",
                                                         "rejections", "performed", "maintenance_writes")})
            result = store.assess(item, report, evidence)
        elif diff is not None:
            if not isinstance(diff, (list, tuple)) or len(diff) != 2:
                raise InvalidRequest("expected two IDs", field="diff")
            result = store.compare(*diff)
        elif export is not None:
            result = store.export(export, output, overwrite)
        elif select is not None:
            item = store.get(select)
            store.require_review(item)
            source = store.source
            binding = {"architecture": {"name": source.qualified_name}, "bundle": source.bundle}
            with self.catalog.trust.extension(binding):
                if "provenance" not in item:
                    store.save(item, record(source, "package", None))
            expected = len(history) if expected_revision is None else expected_revision
            result = store.select(select, expected)
        elif ref is not None:
            item = store.get(ref)
            reviews = store.assessments(item)
            result = {**item, "records": store.history(ref) if "provenance" in item else [],
                      "reviews": reviews, "approved": bool(reviews) and approved(reviews[-1])}
        else:
            result = store.summary()
        return {**store.source.metadata(), **result}

    def compile(self, name, *, definition=None, version=None, model=None, check=False):
        if definition is None:
            if check or version is not None or model is not None:
                raise InvalidRequest("missing definition", field="definition", code="activation.definition")
            return {**self.catalog.describe(name), "fields": self.catalog.describe(name, "extraction")}
        store = self.catalog.store(name)
        source = store.source
        check_payload(model, "model")
        artifact = build(source, definition, version)
        event = record(source, "compile", model)
        result = {"accepted": True, "check": check, **source.metadata(), **artifact, **event}
        warnings = flow_diagnostics(artifact["definition"])
        if warnings:
            result["diagnostics"] = warnings
        if check:
            check_syntax(source.bundle["files"])
            result["trust_status"] = self.catalog.trust.status(source)
        else:
            binding = {"architecture": {"name": source.qualified_name}, "bundle": source.bundle}
            with self.catalog.trust.extension(binding):
                result["created"] = store.save(artifact, event)
        return result

    def _data(self, key):
        if key.startswith("t-"):
            return Trial(self.catalog.home, key).root / "data"
        return self.root / ".actrell" / PROJECT_DIR / "data" / key

    @staticmethod
    def _project_form(binding):
        definition = binding["definition"]
        guide = {**binding["architecture"], "goal": definition["goal"],
                 **form(definition["inputs"], key="inputs"), **capabilities(definition)}
        if not definition["inputs"]:
            guide["open"] = True
        warnings = flow_diagnostics(definition)
        if warnings:
            guide["diagnostics"] = warnings
        return guide

    def define(self, name, definition, *, version=None, check=False):
        if not isinstance(name, str) or not name.startswith("project/"):
            raise InvalidRequest("定义项目架构请用 project/名称", field="name")
        binding = declaration(name, definition)
        self.catalog.project.publish(binding, version, preview=check)
        return {"accepted": True, "check": check, "definition_id": binding["definition_id"],
                **self._project_form(binding)}

    def _package_form(self, name, definition_id, explicit, trial):
        info = self.architectures(name)
        compiled = info.pop("definition")
        if definition_id:
            compiled = self.catalog.store(name).get(definition_id)["definition"]
            info["definition_id"] = definition_id
        fields = compiled["inputs"] if compiled else {}
        guide = form(fields, key="inputs")
        if not fields:
            guide["open"] = True
        ready = any(row.get("approved") and row["definition_id"] == info["definition_id"]
                    for row in info["candidates"])
        warnings = flow_diagnostics(compiled)
        if warnings:
            guide["diagnostics"] = warnings
        if (trial or (not explicit and ready)) and compiled and info["trust_status"] != "required":
            return guide
        guide.update(name=info["qualified_name"], version=info["version"])
        if not trial:
            guide["original"] = info["original"]
        for key in ("definition_id", "code", "requirements", "diagnostics"):
            if info.get(key):
                guide[key] = info[key]
        if info["trust_status"] == "required":
            guide["authorization"] = AUTHORIZE
        if not ready and not trial:
            guide["hint"] = VERBATIM
        return guide

    def start(self, name=None, inputs=None, *, definition=None, version=None, check=False,
              definition_id=None, model=None, trial=False, credential=None):
        explicit = name is not None
        if not explicit:
            name = self.config["architecture"]
        query = inputs is None and definition is None
        if name is None:
            guide = generation(self.catalog.listing(project_only=True))
            if query and definition_id is None and version is None and not trial:
                return guide
            raise InvalidRequest("请指定已有架构或生成项目架构", field="name", code="project.binding", **guide)
        name = self.catalog.qualify(name)
        check_payload(model, "model")
        check_payload(inputs, "inputs")
        project = name.startswith("project/")
        if project:
            if definition is None:
                binding = self.catalog.project.load(name, version, definition_id)
                if query:
                    return self._project_form(binding)
            else:
                if definition_id is not None:
                    raise InvalidRequest("conflicting definition sources", field="definition_id")
                binding = declaration(name, definition)
        else:
            if query:
                return self._package_form(name, definition_id, explicit, trial)
            store = self.catalog.store(name)
            binding = self.catalog.prepare(store, definition, version, definition_id)
            if binding is None:
                raise InvalidRequest(VERBATIM, code="definition.review_required", name=store.source.qualified_name)
            if not trial and not check:
                store.require_review(binding)
        effective = binding["definition"]
        warnings = flow_diagnostics(effective)
        diagnostics = {"diagnostics": warnings} if warnings else {}
        fields = effective["inputs"]
        if inputs is not None and not isinstance(inputs, dict):
            raise InvalidRequest("expected an input object", field="inputs")
        params = validate(fields, inputs) if fields else plain(inputs or {})
        check_payload(params, "inputs")
        document = new_snapshot(binding, params)
        if trial:
            document["id"] = "t-" + document["id"][2:]
        if any(rule["level"] == "verified" for rule in effective.get("participation", [])):
            document["issuers"] = issuers(self.catalog.home)
        signer = authenticate(self.catalog.home, document, credential, ["start", str(self.root), params, check])
        key = document["id"]
        data_dir = self._data(key)
        try:
            with self.catalog.trust.extension(binding) as extension:
                session = Session(document, extension, data_dir, check=check, actor=signer.actor if signer else None)
                try:
                    view = session.start()
                except InvalidRequest as error:
                    if error.field in fields:
                        repair(error, fields, inputs)
                    raise
            if project and definition is not None:
                self.catalog.project.publish(binding, version, preview=check or trial)
            if check:
                return {"accepted": True, "check": True, "definition_id": view["definition_id"],
                        "hint": PREVIEW, **diagnostics}
            if not project and definition is not None and not trial:
                self._save_initial(store, document, model)
            identity = document["architecture"]
            if identity["name"].startswith("builtin/") and document["bundle"]["files"]:
                self.catalog.trust.update(identity["name"], identity["version"])
        except Exception:
            # No instance has been published yet. Only remove this new UUID's files.
            if not check and data_dir.exists():
                rmtree(data_dir)
                if trial:
                    data_dir.parent.rmdir()
            raise
        if trial:
            Trial(self.catalog.home, key).create(document, self.config["storage"]["backend"])
        else:
            self._storage.create(document)
        if session.view_entry:
            try:
                remember(data_dir, view["view_id"], session.view_entry)
            except (ValueError, OSError) as error:
                view.pop("view_id", None)
                view["observation_error"] = str(error)
        if project:
            view.update(identity)
        return {"accepted": True, **view, **diagnostics}

    def _save_initial(self, store, document, model):
        artifact = {"definition": document["definition"], "definition_id": document["definition_id"],
                    "contract_version": document["contract_version"], "architecture_version": store.source.version}
        store.save(artifact, record(store.source, "start", model))
        packaged, _ = store.inspect_package()
        if not packaged or document["definition_revision"]:
            selection = store.select(document["definition_id"], 0, first=True)
            document["definition_revision"] = selection["revision"]

    def read(self, instance_id=None, ref=None, *, since=None, offset=0, limit=20, name=None, credential=None):
        if name is not None and instance_id is not None:
            raise InvalidRequest("按架构名查清单或按实例号接续", field="name")
        if instance_id is None:
            keys = ("instance_id", "revision", "summary", "completed")
            rows = self.instances()
            if name is not None:
                qualified = self.catalog.qualify(name)
                rows = [row for row in rows if row["architecture"]["name"] == qualified]
                return {"instances": [{key: row[key] for key in keys} for row in rows]}
            return {label: [{key: row[key] for key in keys} for row in items]
                    for label, items in (("instances", rows), ("trials", self.trials()))}
        return self._instance(instance_id).read(ref, since=since, offset=offset, limit=limit, credential=credential)

    def act(self, instance_id, action, values=None, *, request_id=None, expected_revision=None, check=False,
            view_id=None, full=False, credential=None, task_id=None):
        options = ExecutionOptions(request_id, expected_revision, check, view_id, full, credential, task_id)
        return self._instance(instance_id).act(action, values, options=options)

    def maintain(self, instance_id, action=None, values=None, *, request_id=None, expected_revision=None, check=False,
                 credential=None):
        options = ExecutionOptions(request_id, expected_revision, check, credential=credential)
        return self._instance(instance_id).maintain(action, values, options=options)

    def trials(self, *, remove=None):
        if remove is not None:
            return Trial(self.catalog.home, remove).remove()
        return list_trials(self.catalog.home)

    def instances(self):
        return plain(self._storage.instances())

    def _instance(self, instance_id):
        check_id(instance_id)
        storage = Trial(self.catalog.home, instance_id) if instance_id.startswith("t-") else self._storage
        return Instance(storage, instance_id, self.catalog.trust, self._data(instance_id), self.root, self.catalog.home)

    def open(self, instance_id):
        instance = self._instance(instance_id)
        instance._snapshot()
        return instance
