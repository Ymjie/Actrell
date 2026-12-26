"""One host protocol for all registered architectures."""

from collections import Counter
from itertools import islice

from .contracts import ExecutionOptions
from .errors import InvalidRequest, InvalidState
from .execution import write
from .ledger import ACTIVE, memory, ticket
from .storage import check_snapshot, header
from .values import plain
from .work import Flow, PROPOSAL

DEFAULT_OPTIONS = ExecutionOptions()


def summary(flow, sealed):
    ledger = flow.ledger
    progress = Counter({key: 0 for key in sorted(ACTIVE | {"done"})})
    progress.update(w["status"] for w in ledger.works.values())
    proposals = flow.proposals() if sealed is None else {}
    available = ["context"]
    if sealed is None:
        available.extend(["advance", "memory"])
        if proposals:
            available.append("propose")
        if progress["ready"]:
            available.append("claim")
        if progress["running"] or progress["blocked"]:
            available.append("submit")
    if sealed is not None:
        status = "sealed"
    elif progress["ready"]:
        status = "ready"
    elif progress["running"]:
        status = "waiting"
    elif progress["blocked"]:
        status = "blocked"
    elif proposals:
        status = "open"
    else:
        status = "blocked"
    active = [{k: w[k] for k in ("work_id", "objective", "status", "reason") if k in w}
              for w in ledger.works.values() if w["status"] in ACTIVE]
    recent = []
    for ref in islice(reversed(ledger.results), 8):
        result = ledger.results[ref]
        if not flow.visible(result):
            continue
        work = ledger.works[result["work_id"]]
        recent.append({"ref": ref, "work_id": work["work_id"], "objective": work["objective"],
                       "status": work["status"], "fields": list(result["values"]),
                       "preview": str(result["values"])[:200]})
    return {"status": status, "instructions": flow.model.instructions,
            "context": flow.read("context", {}), "progress": dict(progress), "active": active,
            "events": ledger.events, "recent": recent[::-1], "available": available,
            "references": list(flow.read("references", {})),
            "proposal": {"fields": PROPOSAL, "kinds": proposals} if proposals else None}


def advance(flow, document):
    if document["sealed"] is None:
        final = flow.read("completion")
        if final is None:
            flow.advance()
            final = flow.read("completion")
        if final is not None:
            if not isinstance(final, dict):
                raise InvalidState("completion must return an object or None")
            for work in flow.ledger.works.values():
                if work["status"] in ACTIVE:
                    if work["key"] and work["status"] == "ready":
                        flow.ledger.move(work, "cancelled")
                    else:
                        raise InvalidState("unfinished work prevents completion")
            document["sealed"] = final
    return {**summary(flow, document["sealed"]), "completed": document["sealed"] is not None,
            "result": document["sealed"]}


class Instance:
    def __init__(self, storage, instance_id, architecture):
        self._storage = storage
        self._id = instance_id
        self._architecture = architecture

    @property
    def id(self):
        return self._id

    def _read(self, transaction=None):
        data = self._storage.read(self.id) if transaction is None else transaction.snapshot
        check_snapshot(data, self.id)
        if data["architecture"] != self._architecture.identity:
            raise InvalidState(f"architecture binding changed for {self.id}")
        self._architecture.check(data["state"])
        return data

    @property
    def state(self):
        return self._read()["state"]

    def context(self, ref=None, *, memory_id=None):
        data = self._read()
        flow = Flow(self._architecture, data)
        response = header(data)
        if ref is None:
            response.update(summary(flow, data["sealed"]))
        elif not isinstance(ref, str):
            raise InvalidRequest("expected a reference", field="ref")
        elif ref in data["works"]:
            response["work"] = ticket(data["works"][ref])
        elif ref in data["results"]:
            if not flow.visible(data["results"][ref]):
                raise InvalidRequest("unavailable result", field="ref")
            response["result"] = data["results"][ref]
        else:
            refs = flow.read("references", {})
            if ref not in refs:
                raise InvalidRequest("unknown reference", field="ref")
            response["value"] = refs[ref]
        if memory_id is not None:
            response["memory"] = memory(data, memory_id)
        return plain(response)

    def advance(self, *, options=DEFAULT_OPTIONS):
        return write(self, "advance", {}, options, lambda d: advance(Flow(self._architecture, d), d))

    def propose(self, params, *, options=DEFAULT_OPTIONS):
        return write(self, "propose", params, options, lambda d: Flow(self._architecture, d).propose(params))

    def claim(self, limit=None, *, work_id=None, options=DEFAULT_OPTIONS):
        return write(self, "claim", [limit, work_id], options,
                     lambda d: Flow(self._architecture, d).claim(limit, work_id))

    def submit(self, claim, params=None, *, form=None, by=None, control=None, reason=None, options=DEFAULT_OPTIONS):
        args = dict(claim=claim, values=params, selected=form, by=by, control=control, reason=reason)
        return write(self, "submit", args, options, lambda d: Flow(self._architecture, d).submit(**args))

    def memory(self, memory_id=None, *, content=None, version=None, options=DEFAULT_OPTIONS):
        if content is None:
            if options != DEFAULT_OPTIONS:
                raise InvalidRequest("read memory without write options")
            data = self._read()
            return {**header(data), "memory": memory(data, memory_id, version=version)}
        return write(self, "memory", [memory_id, content, version], options,
                     lambda d: {"memory": memory(d, memory_id, content, version)})
