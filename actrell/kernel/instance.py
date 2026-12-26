"""Host operations over a version-pinned instance."""

from ..catalog import version
from .constraints import constraints
from .contracts import ExecutionOptions
from .errors import InvalidState
from .execution import write
from .ledger import memory
from .protocol import PAGE, details, summary
from .storage import check_snapshot, header, restore_partitions
from .values import plain
from .work import Flow

DEFAULT = ExecutionOptions()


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

    def context(self, ref=None, *, memory_id=None, offset=0, limit=PAGE):
        doc = self._read()
        result = header(doc)
        if memory_id is not None:
            result["memory"] = memory(doc, memory_id)
        if ref is None:
            with constraints(doc["bundle"]["files"]) as hooks:
                return plain({**result, **summary(Flow(doc, hooks))})
        with constraints(doc["bundle"]["files"]) as hooks:
            return plain({**result, "ref": ref, **details(Flow(doc, hooks), ref, offset, limit)})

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
