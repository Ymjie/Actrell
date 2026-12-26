"""Host operations over a version-pinned instance."""

from collections import Counter

from ..catalog import version
from .constraints import constraints
from .contracts import ExecutionOptions
from .errors import InvalidRequest, InvalidState
from .execution import write
from .ledger import ACTIVE, memory, ticket
from .storage import PARTITIONS, check_snapshot, header, restore_partitions
from .values import plain
from .work import Flow

DEFAULT = ExecutionOptions()


def summary(flow, gaps=None):
    doc = flow.doc
    sealed = doc["sealed"] is not None
    progress = Counter({key: 0 for key in sorted(ACTIVE | {"done"})})
    progress.update(w["status"] for w in flow.works.values())
    active = [{k: w[k] for k in ("work_id", "kind", "role", "objective", "status", "participant", "reason", "target")
               if k in w} for w in flow.works.values() if w["status"] in ACTIVE]
    actions = ["context", "memory"]
    if not sealed:
        actions.append("advance")
        actions.append("propose")
        if progress["ready"] and flow.slots():
            actions.append("claim")
        if progress["running"] or progress["blocked"]:
            actions.append("submit")
    if gaps is None:
        gaps = [] if sealed else flow.gaps()
    recent = []
    for result in list(flow.results.values())[-8:]:
        work = flow.works[result["work_id"]]
        fields = {key: result[key] for key in ("result_id", "kind", "work_id", "author", "version")}
        recent.append({**fields, "objective": work["objective"], "current": flow.current(result["result_id"], {})})
    definition = flow.definition
    candidate = doc["delivery"] or {}
    return {"goal": definition["goal"], "inputs": doc["inputs"], "rules": definition["rules"],
            "roles": flow.roles, "dynamic_roles": definition["dynamic_roles"], "open": definition["open"],
            "kinds": list(definition["kinds"]), "completion": flow.end, "parallel": doc["parallel"],
            "free": flow.slots() if doc["parallel"] else None, "progress": progress, "active": active,
            "recent": recent, "changes": doc["events"][-6:], "gaps": gaps, "actions": actions,
            "decisions": [w["work_id"] for w in active if w["kind"] == "review"],
            "delivery": doc["delivery"], "rationale": candidate.get("rationale"),
            "deliverables": candidate.get("results", []) if candidate.get("valid") else [],
            "sealed": sealed, "final": flow.state["final"], "refs": ["original", "definition", "state", "works", "results"]}


class Instance:
    def __init__(self, storage, instance_id):
        self._storage = storage
        self.id = instance_id

    def _read(self, transaction=None):
        doc = transaction.snapshot if transaction else self._storage.read(self.id)
        check_snapshot(doc, self.id)
        restore_partitions(doc)
        if version(doc["bundle"]) != doc["architecture"]["version"]:
            raise InvalidState("architecture snapshot version mismatch")
        return doc

    def context(self, ref=None, *, memory_id=None):
        doc = self._read()
        result = header(doc)
        if memory_id is not None:
            result["memory"] = memory(doc, memory_id)
        if ref is None:
            with constraints(doc["bundle"]["files"]) as hooks:
                return plain({**result, **summary(Flow(doc, hooks))})
        if ref == "original":
            detail = doc["bundle"]["original"]
        elif ref in ("definition", "state", "roles", "results", "delivery", *PARTITIONS):
            detail = doc[ref]
        elif ref == "works":
            detail = {key: ticket(work) for key, work in doc["works"].items()}
        elif ref in doc["history"]:
            detail = doc["history"][ref]
        elif ref in doc["works"]:
            detail = ticket(doc["works"][ref])
        elif ref in doc["results"]:
            detail = doc["results"][ref]
        else:
            raise InvalidRequest("unknown reference", field="ref")
        return plain({**result, "ref": ref, "detail": detail})

    def advance(self, *, options=DEFAULT):
        def perform(flow):
            gaps = [] if flow.doc["sealed"] else flow.advance()
            return {**summary(flow, gaps), "completed": not gaps}
        return write(self, "advance", {}, options, perform)

    def propose(self, proposal, *, options=DEFAULT):
        return write(self, "propose", proposal, options, lambda flow: flow.propose(proposal))

    def claim(self, limit=None, *, by="host", work_id=None, options=DEFAULT):
        args = {"participant": by, "limit": limit, "work_id": work_id}
        return write(self, "claim", args, options, lambda flow: flow.claim(**args))

    def submit(self, claim, values=None, *, control=None, reason=None, options=DEFAULT):
        args = {"claim": claim, "values": {} if values is None else values, "control": control, "reason": reason}
        return write(self, "submit", args, options, lambda flow: flow.submit(**args))

    def memory(self, memory_id=None, *, content=None, version=None, options=DEFAULT):
        args = {"memory_id": memory_id, "content": content, "version": version}
        if content is None:
            return memory(self._read(), **args)
        return write(self, "memory", args, options, lambda doc: memory(doc, **args))
