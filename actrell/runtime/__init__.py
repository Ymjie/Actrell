"""Project boundary for architecture discovery and immutable instance bindings."""

from pathlib import Path
from shutil import rmtree

from ..catalog import Catalog
from ..catalog.definitions import build, compare_definitions, record
from ..catalog.project import ProjectLibrary
from ..catalog.schema import capabilities, flow_diagnostics
from ..catalog.reviews import METRICS, USABILITY, approved, checked_checklist, REPORT
from .extension import check_syntax
from .history import replay, usage
from .identity import authenticate, issuers, profile_path
from .instance import Instance
from ..interaction import list_page, repair, validate
from ..interaction.forms import form
from ..interaction.advice import explain, guidance_path, help_detail, suggestions
from ..interaction.guidance import AUTHORING_HINT, AUTHORIZE, PREVIEW, PUBLIC_GUIDES, VERBATIM, generation, public_guide
from ..kernel.contracts import ExecutionOptions, parse
from ..kernel.errors import InvalidRequest
from ..kernel.payload import check_payload
from ..kernel.storage import PROJECT_DIR, check_id, new_snapshot
from ..kernel.values import plain
from .project import load_config
from .session import Session
from ..storage.registry import select_backend
from .trials import Trial, list_trials
from .views import locate, publish


class Runtime:
    def __init__(self, root=".", *, config=None, storage=None, profile="default"):
        self.root = Path(root).resolve()
        self.catalog = Catalog(ProjectLibrary(self.root))
        self.identity = profile_path(self.catalog.home, profile)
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

    def architectures(self, name=None, *, ref=None, replace=None, version=None, query=None):
        if query is not None and any(arg is not None for arg in (name, ref, replace, version)):
            raise InvalidRequest("--query 用于检索架构", field="query")
        if replace is not None or version is not None:
            if not (name and replace and version) or ref is not None:
                raise InvalidRequest("需提供目标名、--replace 候选架构名和 --version 目标版本")
            return self.catalog.project.replace(name, replace, version)
        if name is None:
            return {**self.catalog.listing(self.catalog.trust, query=query), "hint": AUTHORING_HINT}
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
                    behavior=None, reconstruct=None, review=None, report=None):
        store = self.catalog.store(name)
        history = store.selections()
        if sum(arg is not None for arg in (ref, select, diff, export, behavior, reconstruct, review)) > 1:
            raise InvalidRequest("conflicting definition operations")
        if (review is None) != (report is None):
            raise InvalidRequest("use --review ID with --report -", field="report")
        if expected_revision is not None and select is None:
            raise InvalidRequest("expected selection", field="expected_revision")
        if export is None and (output is not None or overwrite is not None):
            raise InvalidRequest("expected export", field="output")
        if reconstruct is not None:
            item = store.get(reconstruct)
            return {"definition_id": reconstruct, "definition": item["definition"],
                    "files": plain(store.source.bundle["files"])}
        if behavior is not None:
            item = store.get(behavior)
            trials = [row for row in self.trials() if row["definition_id"] == behavior and
                      row["architecture"] == {"name": store.source.qualified_name, "version": store.source.version}]
            executed = {action for row in trials for action in row["performed"]}
            declared = set(item["definition"].get("intelligence", {}))
            result = {"definition_id": behavior, "behavior": item["definition"],
                      "usability": {**USABILITY, "cost": list(METRICS)},
                      "trial_start": {"name": store.source.qualified_name, "definition_id": behavior, "trial": True},
                      "trials": trials, "untested_intelligence": sorted(declared - executed)}
        elif review is not None:
            item = store.get(review)
            report = parse(REPORT, report)
            evidence = []
            for key in report["trials"]:
                summary = Trial(self.catalog.home, key).summary()
                if summary["definition_id"] != review or summary["architecture"] != {
                        "name": store.source.qualified_name, "version": store.source.version}:
                    raise InvalidRequest("需要当前候选的试跑", field="trials", ref=key)
                evidence.append({"architecture_version": store.source.version, **{
                    k: summary[k] for k in ("trial_id", "definition_id", "revision", "completed",
                                            "rejections", "performed", "maintenance_writes")}})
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

    def compile(self, name, *, definition=None, version=None, model=None, check=False, checklist=None):
        if definition is None:
            if check or version is not None or model is not None or checklist is not None:
                raise InvalidRequest("missing definition", field="definition", code="activation.definition")
            return {**self.catalog.describe(name), "fields": self.catalog.describe(name, "extraction"),
                    "hint": AUTHORING_HINT}
        store = self.catalog.store(name)
        source = store.source
        check_payload(model, "model")
        artifact = build(source, definition, version)
        event = record(source, "compile", model)
        result = {"accepted": True, "check": check, **source.metadata(), **artifact, **event}
        if checklist is not None:
            checklist = checked_checklist(source, checklist)
            result["checklist"] = checklist
        result["guidance_path"] = str(guidance_path(source.directory / "guidance", artifact["definition_id"]))
        advice = self.catalog.guidance(source.qualified_name, artifact["definition_id"])
        warnings = flow_diagnostics(artifact["definition"])
        if "guidance_error" in advice:
            warnings.append(advice["guidance_error"])
        if warnings:
            result["diagnostics"] = warnings
        if check:
            check_syntax(source.bundle["files"])
            result["trust_status"] = self.catalog.trust.status(source)
        else:
            binding = {"architecture": {"name": source.qualified_name}, "bundle": source.bundle}
            with self.catalog.trust.extension(binding):
                result["created"] = store.save(artifact, event, checklist)
        return result

    def _data(self, key):
        if key.startswith("t-"):
            return Trial(self.catalog.home, key).root / "data"
        return self.root / ".actrell" / PROJECT_DIR / "data" / key

    def _start_advice(self, name, key, fields, guide):
        advice = self.catalog.guidance(name, key)
        if "guidance_error" in advice:
            guide.setdefault("diagnostics", []).append(advice["guidance_error"])
        if "guidance_version" in advice:
            guide["guidance_version"] = advice["guidance_version"]
        hints = list(suggestions(advice, "start", {}, fields))
        if hints:
            guide["hints"] = hints

    def _project_form(self, binding):
        definition = binding["definition"]
        guide = {**binding["architecture"], "goal": definition["goal"],
                 **form(definition["inputs"], key="inputs"), **capabilities(definition)}
        if not definition["inputs"]:
            guide["open"] = True
        warnings = flow_diagnostics(definition)
        if warnings:
            guide["diagnostics"] = warnings
        self._start_advice(guide["name"], binding["definition_id"], definition["inputs"], guide)
        return guide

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
        if compiled:
            self._start_advice(name, info["definition_id"], fields, guide)
        if (trial or (not explicit and ready)) and compiled and info["trust_status"] != "required":
            return guide
        guide.update(name=info["qualified_name"], version=info["version"])
        if compiled:
            guide.update(goal=compiled["goal"], **capabilities(compiled))
        if not trial and not ready:
            guide["original"] = info["original"]
        elif not trial:
            guide["original_ref"] = "original"
        for key in ("definition_id", "code", "requirements", "diagnostics"):
            if info.get(key):
                guide[key] = info[key]
        if info["trust_status"] == "required":
            guide["authorization"] = AUTHORIZE
        if not ready and not trial:
            guide["hint"] = VERBATIM
        return guide

    def start(self, name=None, inputs=None, *, version=None, check=False,
              definition_id=None, trial=False):
        explicit = name is not None
        if not explicit:
            name = self.config["architecture"]
        query = inputs is None
        if name is None:
            guide = generation(self.catalog.listing(project_only=True))
            if query and definition_id is None and version is None and not trial:
                return guide
            raise InvalidRequest("请先编写架构文件，再按名启动", field="name", code="project.binding", **guide)
        name = self.catalog.qualify(name)
        check_payload(inputs, "inputs")
        project = name.startswith("project/")
        if project:
            binding = self.catalog.project.load(name, version, definition_id)
            if query:
                return self._project_form(binding)
        else:
            if query:
                return self._package_form(name, definition_id, explicit, trial)
            store = self.catalog.store(name)
            binding = self.catalog.prepare(store, version, definition_id)
            if binding is None:
                raise InvalidRequest(VERBATIM, code="definition.review_required", name=store.source.qualified_name)
            if not trial and not check:
                store.require_review(binding)
        binding.update(self.catalog.guidance(name, binding["definition_id"]))
        effective = binding["definition"]
        warnings = flow_diagnostics(effective)
        if "guidance_error" in binding:
            warnings.append(binding["guidance_error"])
        diagnostics = {"diagnostics": warnings} if warnings else {}
        fields = effective["inputs"]
        if inputs is not None and not isinstance(inputs, dict):
            raise InvalidRequest("expected an input object", field="inputs")
        try:
            params = validate(fields, inputs, key="inputs") if fields else plain(inputs or {})
        except InvalidRequest as error:
            error.violation["owner"] = "architecture"
            explain(error, binding, "start", {})
            raise
        check_payload(params, "inputs")
        document = new_snapshot(binding, params)
        if trial:
            document["id"] = "t-" + document["id"][2:]
        if any(rule["level"] == "verified" for rule in effective.get("participation", [])):
            document["issuers"] = issuers(self.catalog.home)
        signer = authenticate(self.identity, document, ["start", str(self.root), params, check], create=not check)
        key = document["id"]
        data_dir = self._data(key)
        try:
            with self.catalog.trust.extension(binding) as extension:
                session = Session(document, extension, data_dir, check=check, actor=signer.actor if signer else None)
                try:
                    view = session.start()
                except InvalidRequest as error:
                    if error.field in fields:
                        repair(error, fields, inputs, key="inputs")
                    explain(error, document, "start", session.signals)
                    raise
            if check:
                return {"accepted": True, "check": True, "definition_id": view["definition_id"],
                        "hint": PREVIEW, **diagnostics}
            if project and not trial:
                self.catalog.project.archive(binding)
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
                publish(self.root, data_dir, view, session.view_entry)
            except (ValueError, OSError) as error:
                view.pop("view_id", None)
                view["observation_error"] = str(error)
        if project:
            view.update(identity)
        return {"accepted": True, **view, **diagnostics}

    def _architecture(self, name, ref, version, against, offset, limit):
        name = self.catalog.qualify(name)
        project = self.catalog.project
        if ref == "versions":
            if version is not None or not name.startswith("project/"):
                raise InvalidRequest("versions 按项目架构名列出归档版本", field="name")
            return {"name": name, **list_page(project.versions(name), offset, limit, "versions")}
        if ref == "architecture" and not name.startswith("project/"):
            item = self._package_form(name, None, True, False)
            if version is not None and item["version"] != version:
                raise InvalidRequest("架构版本已变化", field="version", current=item["version"])
            return item
        binding = self.catalog.binding(name, version)
        identity = {**binding["architecture"], "definition_id": binding["definition_id"]}
        if ref == "architecture":
            if version is None:
                project.archive(binding)
            return {**self._project_form(binding), **identity, "path": str(project.path(name)),
                    "guidance_path": str(guidance_path(self.catalog.guidance_directory(name), binding["definition_id"]))}
        if ref == "definition":
            return {**identity, "definition": binding["definition"]}
        other = self.catalog.binding(**against)
        return {"left": identity, "right": {**other["architecture"], "definition_id": other["definition_id"]},
                **compare_definitions(binding["definition"], other["definition"])}

    def read(self, instance_id=None, ref=None, *, since=None, offset=0, limit=20, name=None, view_id=None,
             query=None, version=None, against=None):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 200:
            raise InvalidRequest("expected offset >= 0 and limit 1..200")
        if view_id is not None:
            if instance_id is not None or name is not None or ref == "replay":
                raise InvalidRequest("视图用于当前实例局部读取，回放请使用实例号", field="view_id")
            instance_id = locate(self.root, view_id)
        if name is not None and instance_id is not None:
            raise InvalidRequest("按架构名查清单或按实例号接续", field="name")
        if query is not None and (ref != "architectures" or not isinstance(query, str) or not query.strip()):
            raise InvalidRequest("query 用于检索架构", field="query")
        if against is not None:
            if (ref not in ("diff", "replay") or not isinstance(against, dict) or not against.get("name") or
                    against.keys() - {"name", "version"}):
                raise InvalidRequest("against 填对照架构的 name 和可选 version", field="against")
        if instance_id is not None:
            if ref == "replay":
                if not against or version is not None or since is not None:
                    raise InvalidRequest("回放需要 against 指定目标架构", field="against")
                original = self._instance(instance_id)._snapshot()
                return replay(original, self.catalog.binding(**against))
            if query is not None or version is not None or against is not None:
                raise InvalidRequest("请按实例引用读取", field="ref")
            return self._instance(instance_id).read(ref, since=since, offset=offset, limit=limit, view_id=view_id)
        if since is not None:
            raise InvalidRequest("since 需要实例号", field="since")
        if name and ref == "original":
            return self.catalog.describe(name, ref)
        if isinstance(ref, str) and ref.startswith("help/"):
            document = {}
            if name:
                binding = self.catalog.binding(name, version)
                qualified = binding["architecture"]["name"]
                key = binding["definition_id"]
                document = {"definition_id": key, **self.catalog.guidance(qualified, key)}
            return {"ref": ref, "detail": help_detail(ref, document)}
        if name is None and version is None and isinstance(ref, str) and ref in PUBLIC_GUIDES:
            return public_guide(ref, self.catalog.project.directory)
        if ref == "architectures" and name is None and version is None:
            listing = self.architectures(query=query)
            items = listing.pop("architectures")
            return {**listing, **list_page(items, offset, limit, "architectures")}
        if ref in ("architecture", "definition", "versions", "diff") and name:
            if ref == "diff" and against is None:
                raise InvalidRequest("请选择对照架构", field="against")
            return self._architecture(name, ref, version, against, offset, limit)
        if ref not in (None, "usage") or (name is None and (ref or version is not None)):
            raise InvalidRequest("请指定架构名或实例号及适用引用", field="ref")
        keys = ("instance_id", "revision", "summary", "completed")
        rows = self.instances()
        if name is not None:
            qualified = self.catalog.qualify(name)
            rows = [row for row in rows if row["architecture"]["name"] == qualified and
                    (version is None or row["architecture"]["version"] == version)]
            if ref == "usage":
                stats = usage(rows, lambda key: self._instance(key)._snapshot())
                return {"name": qualified, **list_page(stats, offset, limit, "versions")}
            return list_page([{key: row[key] for key in keys} for row in rows], offset, limit, "instances")
        return {label: [{key: row[key] for key in keys} for row in items]
                for label, items in (("instances", rows), ("trials", self.trials()))}

    def act(self, view_id, action, values=None, *, expected_revision=None, check=False, full=False):
        options = ExecutionOptions(expected_revision=expected_revision, check=check, view_id=view_id,
                                   full=full)
        return self._instance(locate(self.root, view_id)).act(action, values, options=options)

    def maintain(self, instance_id, action=None, values=None, *, request_id=None, expected_revision=None, check=False):
        options = ExecutionOptions(expected_revision=expected_revision, check=check)
        return self._instance(instance_id).maintain(action, values, options=options, request_id=request_id)

    def trials(self, *, remove=None):
        if remove is not None:
            return Trial(self.catalog.home, remove).remove()
        return list_trials(self.catalog.home)

    def instances(self):
        return plain(self._storage.instances())

    def _instance(self, instance_id):
        check_id(instance_id)
        storage = Trial(self.catalog.home, instance_id) if instance_id.startswith("t-") else self._storage
        return Instance(storage, instance_id, self.catalog.trust, self._data(instance_id), self.root, self.identity)

    def open(self, instance_id):
        instance = self._instance(instance_id)
        instance._snapshot()
        return instance
