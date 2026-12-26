"""Host operations over a version-pinned instance."""

from .libraries import user_home
from .trust import Trust
from .kernel.contracts import ExecutionOptions
from .kernel.execution import write
from .kernel.ledger import memory, ticket
from .kernel.facts import PAGE, advance, details, facts, linked_results
from .kernel.storage import check_snapshot, header
from .kernel.values import plain
from .kernel.work import Flow

from .interaction import Presenter, public

DEFAULT = ExecutionOptions()


class Instance:
    def __init__(self, storage, instance_id, *, presenter=None, trust=None):
        self._trust = trust or Trust(user_home())
        self._presenter = presenter or Presenter()
        self._storage = storage
        self.id = instance_id

    def _read(self):
        doc = self._storage.read(self.id)
        check_snapshot(doc, self.id)
        return doc

    @public
    def context(self, ref=None, *, memory_id=None, offset=0, limit=PAGE):
        data = self._context(ref, memory_id, offset, limit)
        return self._presenter.render("context", data, ref=ref)

    def _context(self, ref, memory_id, offset, limit):
        doc = self._read()
        result = header(doc)
        if memory_id is not None:
            result["memory"] = memory(doc, memory_id)
        if ref is None:
            with self._trust.hooks(doc) as hooks:
                result.update(facts(Flow(doc, hooks)))
                if memory_id is not None:
                    active = [w for w in doc["works"].values() if w["status"] in ("running", "blocked")]
                    if len(active) == 1:
                        result["resume_work"] = ticket(active[0])
                return plain(linked_results(doc, result))
        with self._trust.hooks(doc) as hooks:
            return plain({**result, "ref": ref, **details(Flow(doc, hooks), ref, offset, limit)})

    def _write(self, operation, args, options, perform):
        result = write(self._storage, self.id, operation, args, options, perform, self._trust.hooks)
        return self._presenter.render(operation, result)

    @public
    def advance(self, *, options=DEFAULT):
        return self._write("advance", {}, options, advance)

    @public
    def propose(self, proposal, *, options=DEFAULT):
        return self._write("propose", proposal, options, lambda flow: flow.propose(proposal))

    @public
    def claim(self, limit=None, *, by="host", work_id=None, options=DEFAULT):
        args = {"participant": by, "limit": limit, "work_id": work_id}
        return self._write("claim", args, options, lambda flow: flow.claim(**args))

    @public
    def submit(self, claim, values=None, *, control=None, reason=None, options=DEFAULT):
        args = {"claim": claim, "values": {} if values is None else values, "control": control, "reason": reason}
        return self._write("submit", args, options, lambda flow: flow.submit(**args))

    @public
    def memory(self, memory_id=None, *, content=None, version=None, options=DEFAULT):
        args = {"memory_id": memory_id, "content": content, "version": version}
        if content is None:
            return self._presenter.render("memory", memory(self._read(), **args))
        return self._write("memory", args, options, lambda doc: memory(doc, **args))
