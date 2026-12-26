"""Instance-local roles, immutable assignments, result adoption and review."""

from . import capabilities as rules, changes, delivery, obligations, organization
from .contracts import contract, parse, validate
from .definition import FIELDS, FLAG, NAMES, TEXT, ensure
from .errors import InvalidRequest, InvalidState, issue
from .ledger import ACTIVE, Ledger, ticket
from .payload import check_payload
from .values import plain

CANCEL = contract({"work": TEXT, "reason": TEXT, "by": {**TEXT, "default": "host"}})
PROPOSAL = contract({
    "objective": TEXT, "kind": TEXT, "role": {**TEXT, "required": False},
    "requirements": {**NAMES, "default": []}, "acceptance": {**NAMES, "default": []},
    "depends_on": {**NAMES, "default": []},
    "materials": {**NAMES, "default": []}, "inputs": {"type": "object", "default": {}},
    "submission": FIELDS, "review": FLAG, "reviewer": {**TEXT, "required": False},
})


def initialize(document, hooks):
    definition = document["definition"]
    for name, spec in definition.get("business", {}).items():
        if "default" in spec:
            value = validate(spec["default"], spec, name, lambda _: False)
            document["business"][name] = {"name": name, "schema": spec, "value": value, "version": 1}
    inputs = document["inputs"]
    limit = definition.get("parallel")
    if isinstance(limit, str):
        limit = inputs.get(limit)
        ensure(type(limit) is int and limit > 0, "parallel", "expected a positive integer binding")
    document["parallel"] = limit
    for coverage in definition["completion"]["covers"]:
        ensure(isinstance(inputs.get(coverage["input"]), list), coverage["input"], "expected coverage array")
    for name, spec in definition["roles"].items():
        role = dict(plain(spec), name=name, version=1)
        rules.members(role, inputs)
        document["roles"][name] = role
    for name, kind in definition["kinds"].items():
        organization.bindings(kind, document["roles"].get(kind.get("role"), {}), inputs, name)
    if "ceiling" in definition:
        ensure(limit is None or limit <= definition["ceiling"], "parallel", "exceeds ceiling")
        document["parallel"] = limit or definition["ceiling"]
    for name, value in definition.get("limits", {}).items():
        document["resources"][name] = {"name": name, "limit": value, "version": 1}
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

    def spec(self, kind):
        return self.doc["work_types"].get(kind, self.definition["kinds"].get(kind, {}))

    def current(self, ref, role):
        result = self.results.get(ref)
        if not result or result["kind"] not in role.get("materials", [result["kind"]]):
            return False
        return ref in self.state["current"].get(result["kind"], {}).values()

    def business_versions(self, work):
        versions = {}
        for source in work["bindings"].values():
            if source.startswith("business/") and source not in self.doc["inputs"]:
                name = source.removeprefix("business/")
                row = self.doc["business"].get(name)
                ensure(row, source, "missing business", code="binding.missing", ref=source)
                versions[name] = row["version"]
        return versions

    def prepare(self, work):
        kind = work["kind"]
        spec = self.spec(kind)
        request = work["requested"]
        for key in ("role", "reviewer"):
            selected = spec.get(key, request.get(key))
            ensure(key not in request or request[key] == selected, key,
                   "role mismatch", "contract_conflict", code="role.binding", kind=kind, key=key,
                   expected=selected, actual=request.get(key))
            if selected:
                work[key] = selected
        work["review"] = request["review"] or spec.get("review", False)
        work["acceptance"] = spec.get("acceptance", []) + request["acceptance"]
        work["type_version"] = spec.get("version", 0)
        work["spec"] = spec
        role = self.roles.get(work.get("role"), {})
        ensure("role" not in work or role, "role", "unknown role")
        ensure(kind in role.get("kinds", [kind]), "role", "role cannot perform this kind")
        fields = contract(spec.get("submission", {}), role.get("submission"))
        fields = contract(fields, work["extra"])
        work["assignment"] = role
        work["requirements"] = spec.get("requirements", []) + role.get("requirements", []) + work["instructions"]
        work["bindings"] = spec.get("bind", {})
        self.business_versions(work)
        work["submission"] = {k: v for k, v in fields.items() if k not in work["bindings"]}
        for index, ref in enumerate(work["materials"]):
            ensure(ref == work.get("target") or self.current(ref, role), f"materials[{index}]",
                   "stale or inaccessible result", "stale_reference", code="reference.stale", ref=ref)

    def exclusive(self):
        return self.end.get("exclusive", False) and any(
            w["kind"] == self.end["final"] and w["status"] in ACTIVE for w in self.works.values())

    def kind_blocker(self, kind):
        spec = self.spec(kind)
        if spec.get("status", "active") != "active":
            return [issue("gap.type", kind=kind)]
        role = self.roles.get(spec.get("role"), {})
        if role.get("status", "active") != "active":
            return [issue("gap.role", role=spec["role"])]
        if self.exclusive():
            return [issue("gap.exclusive")]
        if kind == self.end.get("final"):
            return self.prerequisites()
        return None

    def propose(self, data):
        if isinstance(data, dict):
            ensure("work" not in data, "work", "unexpected wrapper", code="proposal.shape", intent="work")
            for intent in (*changes.SCHEMAS, "cancel"):
                if intent in data and (intent != "role" or isinstance(data[intent], dict)):
                    ensure(len(data) == 1, intent,
                           "multiple root fields", code="proposal.shape", intent=intent)
                    try:
                        if intent == "cancel":
                            return self.cancel(data[intent])
                        return changes.change(self, intent, data[intent])
                    except InvalidRequest as error:
                        error.violation["parameters"]["intent"] = intent
                        raise
            ensure("by" not in data, "by", "unexpected actor", code="proposal.shape", intent="work")
            ensure("kind" in data or "objective" in data, "proposal",
                   "missing work fields", code="proposal.shape")
        proposal = parse(PROPOSAL, data)
        kind = proposal["kind"]
        spec = self.spec(kind)
        ensure(kind.strip() == kind and kind != "review" and (spec or self.definition["open"]),
               "kind", "unknown or reserved work kind")
        ensure(proposal["objective"].strip(), "objective", "expected nonempty objective")
        blocker = self.kind_blocker(kind)
        ensure(not blocker, "kind", "work blocked", "unavailable", code="work.blocked", gaps=blocker)
        if "reviewer" in proposal:
            reviewer = self.roles.get(proposal["reviewer"])
            ensure(reviewer and "review" in reviewer.get("kinds", ["review"]), "reviewer", "invalid reviewer role")
        work = self.create(proposal)
        ensure(work["work_id"] not in work["depends_on"], "depends_on", "self dependency")
        ensure(self.roles.get(work.get("role"), {}).get("status", "active") == "active",
               "role", "role unavailable", "unavailable")
        missing = obligations.unmet(self, work)
        for ref in missing:
            ensure(ref not in self.results, "depends_on", f"stale result: {ref}")
        self.hooks.call("validate_proposal", self.doc, work=work)
        return ticket(work)

    def cancel(self, payload):
        data = parse(CANCEL, payload)
        work = self.works.get(data["work"])
        ensure(work and work["status"] in ("queued", "ready"), "work", "expected queued or ready work")
        self.ledger.move(work, "cancelled")
        work["disposition"] = data
        if "target" in work:
            self.ledger.move(self.works[self.results[work["target"]]["work_id"]], "rejected")
        return ticket(work)

    def create(self, proposal):
        proposal["requested"] = {k: proposal[k] for k in ("role", "reviewer", "acceptance", "review") if k in proposal}
        proposal["extra"] = proposal.pop("submission")
        proposal["instructions"] = proposal.pop("requirements")
        work = self.ledger.create(proposal)
        self.prepare(work)
        return work

    def slots(self):
        busy = sum(w["status"] in ("running", "blocked") for w in self.works.values())
        return max(0, (self.doc["parallel"] or len(self.works)) - busy)

    def claim_rules(self, work):
        """Frozen membership and independence constraints shared by discovery and claim."""
        excluded = set(work.get("exclude", []))
        if "approval" in work:
            excluded.add(work["approval"]["by"])
        if "target" in work:
            excluded.add(self.results[work["target"]]["author"])
        if work["review"] and work.get("reviewer"):
            reviewers = self.roles[work["reviewer"]].get("participants", [])
            if len(reviewers) == 1:
                excluded.add(reviewers[0])
        return work["assignment"].get("participants"), excluded

    def claim(self, participant, limit=None, work_id=None):
        ensure(isinstance(participant, str) and participant.strip() == participant and participant,
               "participant", "expected a participant name")
        ensure(limit is None or type(limit) is int and limit > 0, "limit", "expected positive integer")
        ensure(work_id is None or isinstance(work_id, str) and work_id in self.works, "work", "unknown work")
        candidates = [self.works[work_id]] if work_id else self.works.values()
        claimed = []
        slots = self.slots()
        for work in candidates:
            if len(claimed) >= slots or len(claimed) == limit:
                break
            if work["status"] != "ready" or not organization.available(self, work):
                continue
            members, excluded = self.claim_rules(work)
            if members is not None and participant not in members:
                if work_id:
                    raise InvalidRequest("not a role member", field="participant", category="permission")
                continue
            if participant in excluded:
                if work_id or work["review"]:
                    raise InvalidRequest("independent reviewer required", field="participant", category="permission")
                continue
            work["participant"] = participant
            if not work.get("issued"):
                versions = self.business_versions(work)
                if versions:
                    work["business_versions"] = versions
            self.hooks.call("validate_claim", self.doc, work=work, participant=participant)
            self.ledger.renew(work)
            self.ledger.move(work, "running")
            claimed.append(ticket(work))
        if work_id and not claimed:
            status = self.works[work_id]["status"]
            raise InvalidState("work unavailable", code="claim.unavailable", ref=work_id,
                               status=status, slots=slots)
        return {"works": claimed}

    def submit(self, claim, values, control=None, reason=None):
        work = self.ledger.find(claim)
        if control is not None:
            ensure(not values, "control", "unexpected submission during control")
            if control == "cancel":
                self.ledger.move(work, "cancelled")
                if "target" in work:
                    self.ledger.move(self.works[self.results[work["target"]]["work_id"]], "rejected")
                return ticket(work)
            return self.ledger.control(work, control, reason)
        ensure(work["status"] == "running", "claim", "work blocked", code="work.suspended", ref=work["work_id"])
        if work["kind"] == self.end.get("final"):
            gaps = self.prerequisites(exclude=work)
            ensure(not gaps, "kind", "work blocked", "unavailable", code="work.blocked", gaps=gaps)
        fields = self.submission(work, values)
        self.hooks.call("validate_submission", self.doc, work=work, submission=fields, participant=work["participant"])
        result = self.ledger.record(work, fields)
        rules.assign_version(self, work, result)
        receipt = {"result": result}
        if "approval" in work:
            receipt["intent"] = work["approval"]["intent"]
            if fields["approved"]:
                if work["approval"]["intent"] == "delivery":
                    ensure(changes.baseline(self) == work["baseline"], "version", "delivery changed during approval")
                request = plain(work["approval"])
                intent = request.pop("intent")
                changes.change(self, intent, request, approval=work["participant"])
            self.adopt(work, result)
        elif "target" in work:
            rules.decide(self, work, result)
            receipt["target"] = work["target"]
        elif work["review"]:
            receipt["review_work_id"] = rules.review(self, work, result)
        else:
            self.adopt(work, result)
        if "target" in work or "approval" in work:
            receipt["outcome"] = "approved" if fields["approved"] else "rejected"
        else:
            receipt["outcome"] = "pending_review" if work["review"] else "adopted"
        return {**receipt, "status": work["status"]}

    def submission(self, work, values):
        missing = obligations.unmet(self, work)
        ensure(not missing, "depends_on", f"unmet dependencies: {missing}")
        role = work["assignment"]
        for ref in work["materials"]:
            ensure(ref == work.get("target") or self.current(ref, role), "materials", "stale result",
                   "stale_reference", code="reference.stale", ref=ref)
        references = set(work["materials"])

        def resolve(ref):
            if not self.current(ref, role):
                return False
            references.add(ref)
            return True

        fields = parse(work["submission"], values, resolve=resolve)
        spec = work["spec"]
        bindings = {**self.doc["inputs"], "$participant": work["participant"], "$work": work["work_id"]}
        for name, version in work.get("business_versions", {}).items():
            row = self.doc["business"][name]
            source = "business/" + name
            ensure(row["version"] == version, source, "stale business", "stale_reference",
                   code="binding.stale", ref=source, expected=version, current=row["version"])
            bindings[source] = row["value"]
        for key, source in work["bindings"].items():
            ensure(source in bindings, key, "missing bound input")
            base = spec["submission"].get(key, role.get("submission", {}).get(key))
            fields[key] = validate(bindings[source], base, key, resolve)
        for dependency in work.get("depends_on", []):
            if dependency in self.works:
                references.update(self.works[dependency]["results"])
            elif dependency in self.results:
                references.add(dependency)
        check_payload(fields, "submit.values")
        work["references"] = sorted(references)
        return fields

    def adopt(self, work, result):
        kind = work["kind"]
        current = self.state["current"].setdefault(kind, {})
        current[rules.identity(self, work, result)] = result["result_id"]
        if result.get("replaces"):
            rules.invalidate_dependents(self, result["replaces"])
        if kind == self.end.get("final"):
            delivery.fixed(self, work, result)
        elif kind != "review":
            delivery.invalidate(self, issue("change.adopted", result["result_id"]))
        elif not result["values"]["approved"]:
            delivery.invalidate(self, issue("change.rejected", result["result_id"]))
        self.ledger.move(work, "done")

    def prerequisites(self, exclude=None):
        gaps = rules.coverage(self)
        if any(w is not exclude and w["status"] in ACTIVE and not delivery.optional(self, w)
               for w in self.works.values()):
            gaps.append(issue("gap.active"))
        return gaps

    def gaps(self, *, advancing=False):
        gaps = self.prerequisites()
        for name, spec in self.definition.get("business", {}).items():
            if spec["required"] and name not in self.doc["business"]:
                gaps.append(issue("gap.business", "business/" + name))
        candidate = self.doc["delivery"]
        if not candidate or not candidate["valid"]:
            if "final" in self.end:
                gaps.append(issue("gap.final", kind=self.end["final"]))
            else:
                gaps.append(issue("gap.delivery", "delivery"))
        elif not all(self.current(ref, {}) for ref in candidate["results"]):
            gaps.append(issue("gap.stale", "delivery"))
        for name, row in self.doc["obligations"].items():
            status = obligations.status(self, row)
            if status not in ("satisfied", "withdrawn"):
                gaps.append(issue("gap.obligation", "obligation/" + name, status=status))
        additional = self.hooks.call("check_completion", self.doc)
        if additional and advancing:
            delivery.invalidate(self, issue("change.constraint", gaps=additional))
        return gaps + [issue("gap.business_rule", message=text) for text in additional]

    def advance(self):
        for work in self.works.values():
            if work["status"] == "queued" and not obligations.unmet(self, work):
                self.ledger.move(work, "ready")
        self.hooks.call("validate_advance", self.doc)
        gaps = self.gaps(advancing=True)
        if not gaps:
            delivery.seal(self)
        return gaps
