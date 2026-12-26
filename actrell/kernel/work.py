"""Architecture-facing scheduling and host-facing proposal/claim contracts."""

from .contracts import contract, parse, template
from .errors import DeclarationError, InvalidRequest, InvalidState
from .interfaces import query
from .ledger import ACTIVE, Ledger, ticket
from .values import plain

TEXT = {"type": "string", "minLength": 1}
PROPOSAL = contract({
    "objective": TEXT,
    "kind": {"type": "string", "required": False},
    "requirements": {"type": "array", "items": TEXT, "default": []},
    "materials": {"type": "array", "items": {"type": "reference"}, "default": []},
    "acceptance": {"type": "array", "items": TEXT, "default": []},
    "submission": {"type": "object", "default": {}},
    "inputs": {"type": "object", "default": {}},
    "review": {"type": "boolean", "default": False},
})


def form(fields, description, *, action=None, bind=None, more=False):
    return {"fields": contract(fields, bind=bind), "description": description,
            "action": action, "bind": bind or {}, "more": more}


class Flow:
    """An architecture sees business state and work records, never host memory."""
    def __init__(self, model, document):
        self.model = model
        self.hooks = model.hooks
        self.state = document["state"]
        self.ledger = Ledger(document)
        self.offered = set()

    def read(self, name, default=None):
        fn = getattr(self.hooks, name, None)
        return plain(query(fn, self.state)) if fn else default

    def proposals(self):
        active = self.active
        if any(w.get("exclusive") for w in active):
            return {}
        specs = self.read("proposals", {})
        if not isinstance(specs, dict) or not all(isinstance(v, dict) for v in specs.values()):
            raise DeclarationError("expected a mapping of proposal kinds to specifications")
        if any(w["kind"] for w in active):
            specs = {k: v for k, v in specs.items() if not v.get("exclusive")}
        for name, spec in specs.items():
            if not name.strip():
                raise DeclarationError("expected a named proposal specification")
            spec["inputs"] = contract(spec.get("inputs", {}))
            spec["template"] = {"kind": name, "objective": "<string>", "inputs": template(spec["inputs"])}
            base = {}
            if "handler" in spec:
                handler = self.model.action(spec.pop("handler"))
                base = plain(handler.metadata["params"])
                for field in spec.get("bound", []):
                    if field not in base:
                        raise DeclarationError(f"unknown bound field {field}")
                    del base[field]
            spec["submission"] = contract(base, spec.get("submission", {}))
        return specs

    def visible(self, result):
        if not hasattr(self.hooks, "visible"):
            return True
        work = self.ledger.works[result["work_id"]]
        return query(lambda state: self.hooks.visible(state, plain(work), plain(result)), self.state) is True

    def valid_ref(self, key):
        if key in self.ledger.results:
            result = self.ledger.results[key]
            return self.ledger.works[result["work_id"]]["status"] == "done" and self.visible(result)
        if key in self.ledger.works:
            return self.ledger.works[key]["status"] not in ("cancelled", "rejected")
        return key in self.read("references", {})

    def propose(self, params):
        values = parse(PROPOSAL, params, resolve=self.valid_ref)
        choices = self.proposals()
        if len(choices) == 1:
            values.setdefault("kind", next(iter(choices)))
        spec = choices.get(values.get("kind"))
        if spec is None:
            raise InvalidRequest(f"choose an available kind: {list(choices)}", field="kind")
        values["inputs"] = parse(spec["inputs"], values["inputs"], prefix="inputs.", resolve=self.valid_ref)
        values["submission"] = contract(spec["submission"], values["submission"])
        for field in spec.get("bound", []):
            if field in values["submission"]:
                raise InvalidRequest("field already bound by architecture", field="submission." + field)
        values["review"] = values["review"] or spec.get("review", False)
        for key in ("requirements", "acceptance"):
            values[key] = spec.get(key, []) + values[key]
        work = self.ledger.create(**values)
        work["exclusive"] = spec.get("exclusive", False)
        if hasattr(self.hooks, "prepare"):
            work["binding"] = plain(self.hooks.prepare(self.state, plain(work)))
        return {"work_id": work["work_id"], "status": work["status"]}

    @property
    def active(self):
        return [plain(w) for w in self.ledger.works.values() if w["status"] in ACTIVE]

    @property
    def queued(self):
        return [w for w in self.active if w["status"] == "queued"]

    def form(self, name, *, bind=None, choices=None, more=False, auxiliary=False, exclusive=False):
        spec = self.model.action(name)
        if spec.metadata["read_only"] or not spec.available(self.state):
            raise InvalidState(f"unavailable handler: {name}")
        fields = plain(spec.metadata["params"])
        for key, values in (choices or {}).items():
            if key not in fields:
                raise DeclarationError(f"unknown field {key}")
            fields[key]["enum"] = list(values)
        return {**form(fields, spec.metadata["description"], action=name, bind=bind, more=more),
                "auxiliary": auxiliary, "exclusive": exclusive}

    def forms(self, *names):
        return {name: self.form(name) for name in names if self.model.action(name).available(self.state)}

    def start(self, pending, *, forms=None, details=None):
        work = self.ledger.works[pending["work_id"]]
        if forms is None:
            forms = {"result": form({}, "提交工作结果")}
        forms = plain(forms)
        for option in forms.values():
            if not option["more"] and not option.get("auxiliary"):
                if option["bind"].keys() & work["submission"].keys():
                    raise InvalidRequest("field already bound by architecture")
                option["fields"] = contract(option["fields"], work["submission"])
        self.ledger.ready(work, forms, details)

    def offer(self, key, objective, forms, *, details=None, materials=(), requirements=(),
              acceptance=(), review=False, submission=None):
        """Re-declare a fixed work slot on every advance while it is still applicable."""
        if not isinstance(key, str) or not key or key in self.offered:
            raise DeclarationError(f"invalid or duplicate work slot: {key}")
        self.offered.add(key)
        for work in self.ledger.works.values():
            if work["key"] == key and work["status"] in ACTIVE:
                if work["status"] == "ready" and not work.get("issued") and not work["submission"]:
                    work["forms"] = plain(forms)
                    work["details"] = plain(details)
                return work["work_id"]
        work = self.ledger.create(objective, key=key, materials=materials, requirements=requirements,
                                  acceptance=acceptance, review=review, submission=submission)
        self.start(work, forms=forms, details=details)
        return work["work_id"]

    def advance(self):
        if hasattr(self.hooks, "advance"):
            self.hooks.advance(self.state, self)
        else:
            for work in self.queued:
                self.start(work)
        for work in self.ledger.works.values():
            if work["key"] and work["key"] not in self.offered and work["status"] in ("ready", "running", "blocked"):
                self.ledger.move(work, "cancelled")

    def current(self, work):
        if hasattr(self.hooks, "work_current"):
            valid = query(lambda state: self.hooks.work_current(state, plain(work)), self.state)
            if valid is not True:
                raise InvalidState("stale work, refresh with advance")
        for ref in work["materials"]:
            if not self.valid_ref(ref):
                raise InvalidState(f"stale reference: {ref}")

    def claim(self, limit, work_id):
        claims = self.ledger.claim(limit, work_id)
        for item in claims:
            self.current(self.ledger.works[item["work_id"]])
        return {"works": claims}

    def apply(self, work, result):
        option = work["forms"][result["form"]]
        values = result["values"]
        if option["action"]:
            spec = self.model.action(option["action"])
            if not spec.available(self.state) or spec.metadata["read_only"]:
                raise InvalidState("form no longer available")
            params = {k: v for k, v in values.items() if k in spec.metadata["params"]}
            args = parse(spec.metadata["params"], {**params, **option["bind"]})
            result["output"] = plain(spec.function(self.state, **args))
        if hasattr(self.hooks, "receive"):
            self.hooks.receive(self.state, plain(work), plain(result))
        if option["more"]:
            self.ledger.renew(work)
        else:
            self.ledger.move(work, "done")

    def request_review(self, work, result):
        if not result["author"]:
            raise InvalidRequest("review requires a named author", field="by")
        review = self.ledger.create("复核 " + work["objective"], acceptance=work["acceptance"])
        review["target"] = result["result_id"]
        fields = {"verdict": {"enum": ["pass", "fail"]}, "basis": TEXT}
        self.ledger.ready(review, {"review": form(fields, "由原作者以外的实际复核人提交结论和依据")},
                          {"target": result["result_id"], "author": result["author"], "values": result["values"],
                           "requirements": work["requirements"], "materials": work["materials"]})
        result["review_work"] = review["work_id"]
        self.ledger.move(work, "review")

    def decide(self, review, result):
        original = self.ledger.results[review["target"]]
        work = self.ledger.works[original["work_id"]]
        result["review_of"] = original["result_id"]
        if not result["author"] or result["author"] == original["author"]:
            raise InvalidRequest("expected a different named reviewer", field="by")
        if result["values"]["verdict"] == "pass":
            self.current(work)
            parse(work["forms"][original["form"]]["fields"], original["values"], resolve=self.valid_ref)
            self.apply(work, original)
        else:
            if hasattr(self.hooks, "rejected"):
                self.hooks.rejected(self.state, plain(work), plain(result))
            self.ledger.move(work, "rejected")
        self.ledger.move(review, "done")

    def submit(self, claim, values, selected, by, control, reason):
        work = self.ledger.find(claim)
        if control is not None:
            if values or selected or by:
                raise InvalidRequest("control cannot include submission data")
            return {"work": self.ledger.control(work, control, reason)}
        if work["status"] != "running":
            raise InvalidState("resume blocked work first")
        self.current(work)
        forms = work["forms"]
        if selected is None and len(forms) == 1:
            selected = next(iter(forms))
        if not isinstance(selected, str) or selected not in forms:
            raise InvalidRequest(f"choose --form from {list(forms)}", field="form")
        if by is not None and (not isinstance(by, str) or not by.strip()):
            raise InvalidRequest("expected a name", field="by")
        option = forms[selected]
        if option.get("exclusive") and any(w["kind"] and w["work_id"] != work["work_id"] for w in self.active):
            raise InvalidState("finish pending work first")
        values = parse(option["fields"], values, resolve=self.valid_ref)
        result = self.ledger.record(work, selected, values, by.strip() if by else None)
        if "target" in work:
            self.decide(work, result)
        elif work["review"] and not option["more"] and not option.get("auxiliary"):
            self.request_review(work, result)
        else:
            self.apply(work, result)
        response = {"accepted": True, "work_id": work["work_id"], "status": work["status"],
                    "result_id": result["result_id"]}
        if "review_work" in result:
            response["review_work"] = result["review_work"]
        if "output" in result:
            response["output"] = result["output"]
        if work["status"] == "running":
            response["work"] = ticket(work)
        return response
