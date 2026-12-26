"""Host operations over a version-pinned instance."""

from .catalog import version
from .kernel.constraints import constraints
from .kernel.contracts import ExecutionOptions
from .kernel.errors import InvalidState
from .kernel.execution import write
from .kernel.ledger import memory
from .kernel.facts import PAGE, details, facts
from .kernel.storage import check_snapshot, header, restore_partitions
from .kernel.values import plain
from .kernel.work import Flow

from .interaction import Presenter, public

DEFAULT = ExecutionOptions()


class Instance:
    def __init__(self, storage, instance_id, *, presenter=None):
        self._presenter = presenter or Presenter()
        self._storage = storage
        self.id = instance_id

    def _read(self, transaction=None):
        doc = transaction.snapshot if transaction else self._storage.read(self.id)
        check_snapshot(doc, self.id)
        restore_partitions(doc)
        if version(doc["bundle"]) != doc["architecture"]["version"]:
            raise InvalidState("architecture snapshot version mismatch")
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
            with constraints(doc["bundle"]["files"]) as hooks:
                return plain({**result, **facts(Flow(doc, hooks))})
        with constraints(doc["bundle"]["files"]) as hooks:
            return plain({**result, "ref": ref, **details(Flow(doc, hooks), ref, offset, limit)})

    def _write(self, operation, args, options, perform):
        result = write(self, operation, args, options, perform)
        return self._presenter.render(operation, result)

    @public
    def advance(self, *, options=DEFAULT):
        def perform(flow):
            gaps = [] if flow.doc["sealed"] else flow.advance()
            return {**facts(flow, gaps), "completed": not gaps}
        return self._write("advance", {}, options, perform)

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
