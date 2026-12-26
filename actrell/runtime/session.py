"""Compose an architecture's view, optional capabilities and formal operations."""

from contextlib import contextmanager
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from .extension import Context
from ..interaction import forms, page, repair, size, validate
from ..kernel.contracts import contract
from ..kernel.errors import DeclarationError, InvalidRequest, RevisionConflict
from ..kernel.payload import check_payload
from ..kernel.values import plain

RECORD = contract({"name": {"type": "string", "minLength": 1}, "value": {},
                   "version": {"type": "integer", "minimum": 1, "required": False}})
DEFAULT_FINISH = contract({"result": {}})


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
    def __init__(self, doc, extension, directory, *, check=False):
        self.doc = doc
        self.definition = doc["definition"]
        self.extension = extension
        self.directory = directory
        self.mode = "trial" if doc["id"].startswith("t-") else "live"
        if check:
            self.mode = "preview"
        self.fields = {}
        self.team = None
        if "team" in self.definition:
            from ..team import Team
            self.team = Team(doc)

    def context(self, *, writable=False, **kwargs):
        doc = self.doc
        return Context(doc["id"], self.directory, plain(doc["inputs"]), plain(self.definition),
                       doc["state"] if writable else plain(doc["state"]), plain(doc["records"]),
                       doc["revision"], self.mode, team=plain(doc.get("team")), **kwargs)

    def start(self):
        if self.extension.methods:
            with workspace(self.directory, self.mode == "preview") as directory:
                self.directory = directory
                self.extension.call("initialize", self.context(writable=True, request_id=self.doc["id"]))
                self.doc["state"] = plain(self.doc["state"])
                return self.view(full=True)
        return self.view(full=True)

    def observe(self, **query):
        view = self.extension.call("observe", self.context(**query)) if "observe" in self.extension.methods else {}
        declared = view.pop("actions", {})
        can_finish = view.pop("can_finish", True)
        if type(can_finish) is not bool:
            raise DeclarationError("observe.can_finish requires a boolean")
        if not isinstance(declared, dict) or (declared and "act" not in self.extension.methods):
            raise DeclarationError("observe.actions requires an action map and act(ctx)")
        operations = {}
        for name, fields in declared.items():
            if not name.strip() or name in ("record", "finish", "retry"):
                raise DeclarationError(f"invalid or reserved action: {name}")
            operations[name] = contract(fields)
        if self.team:
            available = self.team.actions()
            if operations.keys() & available.keys():
                raise DeclarationError("duplicate team and architecture action")
            operations.update(available)
        if self.definition["records"]:
            operations["record"] = RECORD
        if not self.team:
            operations["finish"] = self.definition.get("finish", DEFAULT_FINISH)
        if not can_finish:
            operations.pop("finish", None)
        return view, operations

    def gaps(self, **kwargs):
        gaps = self.extension.call("evaluate", self.context(**kwargs)) if "evaluate" in self.extension.methods else []
        if self.team:
            gaps.extend(self.team.gaps())
        return gaps

    def detail(self, ref, since, offset, limit):
        doc = self.doc
        if ref == "original":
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
            return page(events, offset, limit)
        if ref == "gaps":
            return self.gaps()
        if ref.startswith("action/"):
            name = ref[7:]
            fields = self.observe()[1].get(name)
            if fields is not None and doc["sealed"] is None:
                return fields
            raise InvalidRequest("unknown action reference", code="reference.unknown", field="ref", ref=ref)
        if self.team:
            detail = self.team.detail(ref, offset, limit)
            if detail is not None:
                return detail
        if ref == "observation" or "observe" in self.extension.methods:
            view, _ = self.observe(ref=None if ref == "observation" else ref, since=since,
                                   offset=offset, limit=limit)
            return view
        raise InvalidRequest("unknown reference", code="reference.unknown", field="ref", ref=ref)

    def view(self, *, full=False, ref=None, since=None, offset=0, limit=20):
        doc = self.doc
        result = {"instance_id": doc["id"], "revision": doc["revision"]}
        if ref:
            detail = self.detail(ref, since, offset, limit)
            if ref.startswith("action/"):
                result.update(forms({ref[7:]: detail}, compact=False))
            return {**result, "ref": ref, "detail": detail}
        if doc["sealed"] is not None:
            return {**result, "completed": True, "delivery": doc["sealed"]}
        if full:
            result.update(goal=self.definition["goal"], definition_id=doc["definition_id"])
            if doc["inputs"]:
                result["inputs"] = doc["inputs"] if size(doc["inputs"]) <= 1200 else {"ref": "inputs"}
            instructions = self.definition["rules"] or doc["bundle"]["original"]
            if size(instructions) > 1600:
                result["rules"] = {"ref": "definition" if self.definition["rules"] else "original"}
            elif not isinstance(instructions, str) or instructions.strip() != result["goal"]:
                result["rules"] = instructions
            if doc["bundle"]["guides"]:
                result["guides"] = list(doc["bundle"]["guides"])
            if doc["records"]:
                result["records"] = (doc["records"] if size(doc["records"]) <= 1200
                                     else {"ref": "records", "count": len(doc["records"])})
        if since is not None:
            result["changes"] = self.detail("events", since, offset, limit)
        view, operations = self.observe(since=since, offset=offset, limit=limit)
        if view:
            result["observation"] = view if size(view) <= 2500 else {"ref": "observation"}
        if self.team:
            result["team"] = self.team.view(full=full)
        gaps = self.gaps()
        if gaps:
            result["gaps"] = gaps if size(gaps) <= 1000 else {"ref": "gaps", "count": len(gaps)}
        result.update(forms(operations))
        return result

    def prepare(self, action, values):
        _, operations = self.observe()
        if action not in operations:
            if action == "finish":
                gaps = self.gaps()
                if gaps:
                    raise InvalidRequest("incomplete", code="finish.incomplete", gaps=gaps)
            raise InvalidRequest("action unavailable", field="action", code="action.unavailable",
                                 available=list(operations))
        resolver = self.team.resolve if self.team else None
        self.fields = operations[action]
        parsed = validate(self.fields, values, resolver)
        check_payload(parsed, "values")
        return parsed

    def repair(self, error, values):
        if error.field and error.field.split(".")[0].split("[")[0] in self.fields:
            repair(error, self.fields, values, self.team.resolve if self.team else None)

    def external(self, action):
        return action not in ("record", "finish") and not (self.team and action in self.team.actions())

    def apply(self, action, values, key):
        doc = self.doc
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
            delivery = self.team.finish(values) if self.team else values
            gaps = self.gaps(action=action, values=plain(values), request_id=key)
            if gaps:
                raise InvalidRequest("incomplete", code="finish.incomplete", gaps=gaps)
            doc["sealed"] = delivery
            return {}
        if self.team and action in self.team.actions():
            return self.team.apply(action, values)
        ctx = self.context(writable=True, action=action, values=plain(values), request_id=key)
        result = self.extension.call("act", ctx)
        doc["state"] = plain(ctx.state)
        return result
