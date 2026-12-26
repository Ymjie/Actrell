"""Instance-local roles, immutable assignments, result adoption and review."""

from . import capabilities as rules, changes
from .storage import restore_partitions
from .contracts import contract, parse, validate
from .definition import FIELDS, FLAG, NAMES, ROLE, TEXT, check_role, ensure
from .errors import InvalidRequest, InvalidState
from .ledger import ACTIVE, Ledger, ticket
from .values import plain

PROPOSAL = contract({
    "objective": TEXT, "kind": TEXT, "role": {**TEXT, "required": False},
    "requirements": {**NAMES, "default": []}, "acceptance": {**NAMES, "default": []},
    "materials": {**NAMES, "default": []}, "inputs": {"type": "object", "default": {}},
    "submission": FIELDS, "review": FLAG, "reviewer": {**TEXT, "required": False},
})
ROLE_CHANGE = contract({"name": TEXT, **ROLE, "version": {"type": "integer", "minimum": 1, "required": False}})


def initialize(document, hooks):
    restore_partitions(document)
    definition = document["definition"]
    for name, spec in definition.get("business", {}).items():
        if "default" in spec:
            value = validate(spec["default"], spec, name, lambda _: False)
            document["business"][name] = {"name": name, "schema": spec, "value": value, "version": 1}
    inputs = document["inputs"]
    limit = definition.get("parallel")
    if isinstance(limit, str):
        limit = inputs.get(limit)
        ensure(type(limit) is int and limit > 0, "parallel", "bind a positive integer")
    document["parallel"] = limit
    for coverage in definition["completion"]["covers"]:
        ensure(isinstance(inputs.get(coverage["input"]), list), coverage["input"], "expected coverage array")
    for name, spec in definition["roles"].items():
        role = dict(plain(spec), name=name, version=1)
        rules.members(role, inputs)
        document["roles"][name] = role
    for name, kind in definition["kinds"].items():
        role = document["roles"].get(kind.get("role"), {})
        for field, source in kind["bind"].items():
            if source in ("$participant", "$work"):
                continue
            path = f"kinds.{name}.bind.{field}"
            ensure(source in inputs, path, f"provide the bound input {source}")
            spec = kind["submission"].get(field, role.get("submission", {}).get(field))
            validate(inputs[source], spec, path, lambda _: False)
    hooks.call("validate_activation", document)
    for role in document["roles"].values():
        hooks.call("validate_role", document, role=role)
    hooks.call("validate_state", document)


class Flow:
    def __init__(self, document, hooks):
        self.doc = document
        self.change = None
        self.business_before = {k: v["value"] for k, v in document["business"].items()}
        self.hooks = hooks
        self.definition = document["definition"]
        self.end = self.definition["completion"]
        self.state = document["state"]
        self.ledger = Ledger(document)
        self.works = self.ledger.works
        self.results = self.ledger.results
        self.roles = document["roles"]

    def change_role(self, data):
        ensure(self.definition["dynamic_roles"], "role", "roles are fixed")
        role = parse(ROLE_CHANGE, data)
        name = role["name"]
        check_role(name, role, self.doc["inputs"])
        ensure(name not in self.definition["roles"], "role", "declared roles are fixed")
        current = self.roles.get(name, {}).get("version")
        ensure(role.get("version") == current, "version", f"expected role version {current}")
        rules.members(role, self.doc["inputs"])
        role["version"] = (current or 0) + 1
        self.roles[name] = role
        for work in self.works.values():
            if work.get("role") == name and not work.get("issued"):
                self.prepare(work)
        self.hooks.call("validate_role", self.doc, role=role)
        return {"role": role}

    def current(self, ref, role):
        result = self.results.get(ref)
        if not result or result["kind"] not in role.get("materials", [result["kind"]]):
            return False
        return ref in self.state["current"].get(result["kind"], {}).values()

    def prepare(self, work):
        kind = work["kind"]
        role = self.roles.get(work.get("role"), {})
        ensure("role" not in work or role, "role", "unknown role")
        ensure(kind in role.get("kinds", [kind]), "role", "role cannot perform this kind")
        spec = self.definition["kinds"].get(kind, {})
        fields = contract(spec.get("submission", {}), role.get("submission"))
        fields = contract(fields, work["extra"])
        work["assignment"] = role
        work["requirements"] = spec.get("requirements", []) + role.get("requirements", []) + work["instructions"]
        work["bindings"] = spec.get("bind", {})
        work["submission"] = {k: v for k, v in fields.items() if k not in work["bindings"]}
        for index, ref in enumerate(work["materials"]):
            ensure(ref == work.get("target") or self.current(ref, role), f"materials[{index}]",
                   "expected a current result within the role's scope")

    def propose(self, data):
        if isinstance(data, dict) and len(data) == 1:
            intent = next(iter(data))
            if intent in changes.SCHEMAS:
                return changes.change(self, intent, data[intent])
        if isinstance(data, dict) and set(data) == {"role"} and isinstance(data["role"], dict):
            return self.change_role(data["role"])
        proposal = parse(PROPOSAL, data)
        kind = proposal["kind"]
        spec = self.definition["kinds"].get(kind, {})
        ensure(kind.strip() == kind and kind != "review" and (spec or self.definition["open"]),
               "kind", "unknown or reserved work kind")
        ensure(proposal["objective"].strip(), "objective", "expected nonempty objective")
        ensure(not any(w["kind"] == self.end["final"] and w["status"] in ACTIVE for w in self.works.values()),
               "kind", "finish or cancel the pending final work before replanning")
        if kind == self.end["final"]:
            gaps = self.prerequisites()
            ensure(not gaps, "kind", "；".join(gaps))
        for key in ("role", "reviewer"):
            if key in spec:
                ensure(proposal.setdefault(key, spec[key]) == spec[key], key, "conflicts with required role")
        if "reviewer" in proposal:
            reviewer = self.roles.get(proposal["reviewer"])
            ensure(reviewer and "review" in reviewer.get("kinds", ["review"]), "reviewer", "invalid reviewer role")
        proposal["review"] |= spec.get("review", False)
        proposal["acceptance"] = spec.get("acceptance", []) + proposal["acceptance"]
        work = self.create(proposal)
        self.hooks.call("validate_proposal", self.doc, work=work)
        return ticket(work)

    def create(self, proposal):
        proposal["extra"] = proposal.pop("submission")
        proposal["instructions"] = proposal.pop("requirements")
        work = self.ledger.create(proposal)
        self.prepare(work)
        return work

    def slots(self):
        busy = sum(w["status"] in ("running", "blocked") for w in self.works.values())
        return (self.doc["parallel"] or len(self.works)) - busy

    def claim(self, participant, limit=None, work_id=None):
        ensure(isinstance(participant, str) and participant.strip() == participant and participant,
               "participant", "provide a participant name")
        ensure(limit is None or type(limit) is int and limit > 0, "limit", "expected positive integer")
        ensure(work_id is None or isinstance(work_id, str) and work_id in self.works, "work", "unknown work")
        candidates = [self.works[work_id]] if work_id else self.works.values()
        claimed = []
        slots = self.slots()
        for work in candidates:
            if len(claimed) >= slots or len(claimed) == limit:
                break
            if work["status"] != "ready":
                continue
            role = work["assignment"]
            if participant not in role.get("participants", [participant]):
                if work_id:
                    raise InvalidRequest("not a role member", field="participant")
                continue
            if (work.get("approval", {}).get("by") == participant or
                    "target" in work and self.results[work["target"]]["author"] == participant):
                if work_id:
                    raise InvalidRequest("independent reviewer required", field="participant")
                continue
            if work["review"] and work.get("reviewer"):
                reviewers = self.roles[work["reviewer"]].get("participants")
                ensure(reviewers != [participant], "participant", "leave an independent reviewer available")
            work["participant"] = participant
            self.hooks.call("validate_claim", self.doc, work=work, participant=participant)
            self.ledger.renew(work)
            self.ledger.move(work, "running")
            claimed.append(ticket(work))
        if work_id and not claimed:
            raise InvalidState("work not ready or no free slot")
        return {"works": claimed}

    def submit(self, claim, values, control=None, reason=None):
        work = self.ledger.find(claim)
        if control is not None:
            ensure(not values, "control", "omit submission during control")
            if control == "cancel":
                self.ledger.move(work, "cancelled")
                if "target" in work:
                    self.ledger.move(self.works[self.results[work["target"]]["work_id"]], "rejected")
                return ticket(work)
            return self.ledger.control(work, control, reason)
        ensure(work["status"] == "running", "claim", "resume blocked work first")
        if work["kind"] == self.end["final"]:
            gaps = self.prerequisites(exclude=work)
            ensure(not gaps, "kind", "；".join(gaps))
        fields = self.submission(work, values)
        self.hooks.call("validate_submission", self.doc, work=work, submission=fields, participant=work["participant"])
        result = self.ledger.record(work, fields)
        rules.assign_version(self, work, result)
        if "approval" in work:
            if fields["approved"]:
                request = plain(work["approval"])
                intent = request.pop("intent")
                changes.change(self, intent, request, approval=work["participant"])
            self.adopt(work, result)
        elif "target" in work:
            rules.decide(self, work, result)
        elif work["review"]:
            rules.review(self, work, result)
        else:
            self.adopt(work, result)
        return {"result": result, "status": work["status"]}

    def submission(self, work, values):
        role = work["assignment"]
        for ref in work["materials"]:
            ensure(ref == work.get("target") or self.current(ref, role), "materials", "stale result, cancel and replan")
        fields = parse(work["submission"], values, resolve=lambda ref: self.current(ref, role))
        spec = self.definition["kinds"].get(work["kind"], {})
        bindings = {**self.doc["inputs"], "$participant": work["participant"], "$work": work["work_id"]}
        for key, source in work["bindings"].items():
            ensure(source in bindings, key, "missing bound input")
            base = spec["submission"].get(key, role.get("submission", {}).get(key))
            fields[key] = validate(bindings[source], base, key, lambda ref: self.current(ref, role))
        return fields

    def adopt(self, work, result):
        kind = work["kind"]
        current = self.state["current"].setdefault(kind, {})
        current[rules.identity(self, work, result)] = result["result_id"]
        if kind == self.end["final"]:
            self.state["final"] = result["result_id"]
        elif kind != "review":
            self.state["final"] = None
        self.ledger.move(work, "done")

    def prerequisites(self, exclude=None):
        gaps = rules.coverage(self)
        if any(w is not exclude and w["status"] in ACTIVE for w in self.works.values()):
            gaps.append("尚有工作未结束")
        return gaps

    def gaps(self):
        gaps = self.prerequisites()
        if not self.state["final"]:
            gaps.append("缺少最终交付 " + self.end["final"])
        return gaps + self.hooks.call("check_completion", self.doc)

    def advance(self):
        for work in self.works.values():
            if work["status"] == "queued":
                self.ledger.move(work, "ready")
        self.hooks.call("validate_advance", self.doc)
        gaps = self.gaps()
        if not gaps:
            self.doc["sealed"] = {"result": self.state["final"]}
        return gaps
