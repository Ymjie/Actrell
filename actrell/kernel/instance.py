"""A handle retains only the instance location and architecture definition."""

from .contracts import ExecutionOptions
from .errors import InvalidState
from .execution import execute
from .interfaces import query
from .storage import check_snapshot, header
from .values import plain

DEFAULT_OPTIONS = ExecutionOptions()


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
        """Read a detached snapshot of the full business state."""
        return self._read()["state"]

    def context(self):
        data = self._read()
        state = data["state"]
        model = self._architecture
        summary = query(model.context, state) if model.context else state
        groups = sorted({item.metadata["group"] for item in model.available(state).values()})
        return {**header(data), "context": plain(summary), "groups": groups, "instructions": model.instructions}

    def describe(self, name=None):
        data = self._read()
        state = data["state"]
        if name is not None:
            spec = self._architecture.action(name)
            if not spec.available(state):
                raise InvalidState(f"action unavailable: {name}")
            return {**header(data), **spec.describe(state)}
        actions = {key: spec.describe(state) for key, spec in self._architecture.available(state).items()}
        return {**header(data), "actions": actions}

    def execute(self, name, params=None, *, options=DEFAULT_OPTIONS):
        return execute(self, name, params, options)
