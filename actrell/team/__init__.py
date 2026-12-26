"""Optional organization, work, review and delivery capability."""

from ..interaction import page, size
from ..interaction.forms import form
from ..kernel.contracts import contract
from ..kernel.errors import InvalidRequest
from . import changes, delivery, organization
from .definition import TEXT
from .ledger import ACTIVE, ticket
from .work import CANCEL, PROPOSAL, Flow, initialize

PARTITIONS = ("roles", "work_types", "obligations", "decisions", "business", "resources",
              "history", "works", "results")
ASSIGN = contract(PROPOSAL, {"participant": {**TEXT, "required": False}, "start": {"type": "boolean", "default": True}})


def participant_field(members):
    if members is None:
        return {**TEXT, "required": False}
    field = {"type": "string", "enum": members}
    if len(members) == 1:
        field["default"] = members[0]
    return field


def change_fields(flow, intent):
    fields = changes.schema(intent)
    allowed = changes.permission(flow.definition, intent)
    if isinstance(allowed, list):
        fields["participant"] = participant_field(allowed)
    if intent == "delivery" and flow.doc["delivery"]:
        fields["version"] = {"enum": [flow.doc["delivery"]["version"]]}
    if intent == "role" and not any(role.get("mutable") or name not in flow.definition["roles"]
                                    for name, role in flow.roles.items()):
        fields["duties"] = TEXT
    return contract(fields)


class Team:
    def __init__(self, instance):
        if "team" not in instance:
            data = {name: {} for name in PARTITIONS}
            data.update(delivery=None, state={"current": {}, "final": None}, inputs=instance["inputs"],
                        definition={**instance["definition"]["team"], "inputs": instance["definition"]["inputs"]})
            initialize(data)
            instance["team"] = data
        self.data = instance["team"]
        self.data["revision"] = instance["revision"]
        self.flow = Flow(self.data)
        self.submitted = None

    def resolve(self, ref):
        return self.flow.current(ref, {})

    def gaps(self):
        return self.flow.gaps()

    def eligible(self, work):
        members, excluded = self.flow.claim_rules(work)
        if members is not None:
            return [name for name in members if name not in excluded]
        return None

    def actions(self):
        actions = {}
        flow = self.flow
        for key, row in flow.works.items():
            if row["status"] == "ready" and flow.slots() and organization.available(flow, row):
                members = self.eligible(row)
                if members != []:
                    field = participant_field(members)
                    if members is None and (flow.claim_rules(row)[1] or row["spec"].get("key") == "$participant"):
                        field = TEXT
                    actions["take/" + key] = contract({"participant": field})
            if row["status"] in ("running", "blocked"):
                credential = {"claim": {"enum": [row["claim"]]}}
                if row["status"] == "running":
                    actions["submit/" + key] = contract({**credential, "values": {"type": "object", "fields": row["submission"]}})
                controls = ["resume" if row["status"] == "blocked" else "block", "release", "cancel"]
                actions["control/" + key] = contract({**credential, "control": {"enum": controls},
                                                    "reason": {**TEXT, "required": False}})
        candidate = self.data["delivery"]
        if candidate and candidate["valid"]:
            actions["finish"] = {}
        elif changes.permission(flow.definition, "delivery") and any(self.resolve(k) for k in flow.results):
            name = "delivery" if "delivery" in flow.definition["approvals"] else "finish"
            actions[name] = change_fields(flow, "delivery")
        if not flow.exclusive():
            actions["assign"] = ASSIGN
        if any(w["status"] in ("queued", "ready") for w in flow.works.values()):
            actions["cancel"] = CANCEL
        for intent in changes.PARTITIONS:
            if changes.permission(flow.definition, intent):
                actions[intent] = change_fields(flow, intent)
        return actions

    def _take(self, key, participant):
        work = self.flow.works[key]
        members = self.eligible(work)
        if participant is None:
            if members is not None and len(members) == 1:
                participant = members[0]
            elif members is not None or self.flow.claim_rules(work)[1] or work["spec"].get("key") == "$participant":
                raise InvalidRequest("请选择实际业务参与者", field="participant", members=members)
            else:
                participant = "host"
        self.flow.claim(participant, work_id=key)
        return {"work_id": key, "claim": work["claim"], **form(work["submission"], key="values")}

    def _assign(self, params):
        actor = params.pop("participant", None)
        start = params.pop("start")
        key = self.flow.propose(params)["work_id"]
        self.flow.refresh()
        work = self.flow.works[key]
        members = self.eligible(work)
        anonymous = members is None and work["spec"].get("key") != "$participant"
        chosen = actor or anonymous or (members and len(members) == 1)
        if start and chosen and "take/" + key in self.actions():
            return self._take(key, actor)
        if actor:
            raise InvalidRequest("工作尚不能由指定成员接手", field="participant")
        return {"work_id": key, "status": work["status"]}

    def apply(self, action, params):
        intent, _, key = action.partition("/")
        if intent == "assign":
            result = self._assign(params)
        elif intent == "cancel":
            result = self.flow.cancel(params)
        elif intent == "take":
            result = self._take(key, params.get("participant"))
        elif intent in ("submit", "control"):
            work = self.flow.works[key]
            if params["claim"] != work["claim"]:
                raise InvalidRequest("领取已过期", field="claim", code="claim.expired")
            result = self.flow.submit(params["claim"], params.get("values", {}), params.get("control"), params.get("reason"))
            if intent == "submit":
                self.submitted = result["result"]["result_id"]
        else:
            result = changes.change(self.flow, intent, params)
        self.flow.refresh()
        return result

    def finish(self, values):
        if values:
            changes.change(self.flow, "delivery", values)
        gaps = self.gaps()
        if gaps:
            raise InvalidRequest("incomplete", code="finish.incomplete", gaps=gaps)
        final = delivery.seal(self.flow)
        rows = {key: self.flow.results[key]["values"] for key in final["results"]}
        if size(rows) <= 3000:
            final["values"] = rows
        return final

    def detail(self, ref, offset, limit):
        if ref == "team":
            return self.view()
        if ref == "delivery":
            return {"candidate": self.data["delivery"], "conditions": self.flow.end, "gaps": self.gaps()}
        intent, _, key = ref.partition("/")
        if key and intent in changes.PARTITIONS:
            return self.data[changes.PARTITIONS[intent]].get(key)
        if ref in PARTITIONS:
            return page(self.data[ref], offset, limit)
        if ref in self.flow.works:
            return ticket(self.flow.works[ref])
        for name in ("results", "history"):
            if ref in self.data[name]:
                return self.data[name][ref]
        return None

    def view(self, *, full=False):
        active = []
        for work in self.flow.works.values():
            if work["status"] not in ACTIVE:
                continue
            if work["status"] == "review":
                # The review work carries the original objective and acceptance criteria.
                active.append({k: work[k] for k in ("work_id", "status", "participant")})
                continue
            row = {k: work[k] for k in ("work_id", "status", "objective", "participant", "requirements",
                                        "target", "materials", "acceptance", "inputs", "reason") if work.get(k)}
            if work.get("target") and work["target"] != self.submitted:
                row["target_values"] = self.flow.results[work["target"]]["values"]
            if work["status"] == "ready":
                members = self.eligible(work)
                if members is not None:
                    row["members"] = members
                excluded = self.flow.claim_rules(work)[1]
                if excluded:
                    row["exclude"] = sorted(excluded)
            active.append(row)
        current = [key for key in self.flow.results if self.resolve(key)]
        result = {"kinds": list(dict.fromkeys([*self.flow.definition["kinds"], *self.data["work_types"]])),
                  "roles": list(self.flow.roles), "current": current,
                  "active": active, "delivery": self.data["delivery"]}
        if full:
            result["guide"] = "references/team.md"
        refs = {"active": "works", "current": "results", "kinds": "definition"}
        return {name: value if size(value) <= 1300 else {"ref": refs.get(name, name)}
                for name, value in result.items() if value}
