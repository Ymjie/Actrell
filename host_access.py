"""Access to scoped snapshots and observations on behalf of the direct parent."""

from .kernel import PermissionDenied
from .binding import Store
from .lib.execution import execute


class HostAccess:
    """Restrict host-originated observations to the authenticated parent."""

    def __init__(self, environment, work_id, actor="main", key=None, capacity=None):
        if actor == "main" and key is not None:
            raise ValueError("member key requires a member parent")
        if actor != "main" and not key:
            raise ValueError("member entry required")
        self.work_id = work_id
        self._store = Store(environment if actor == "main" else None, work_id, actor,
                            project=environment.project, member_key=key, capacity=capacity, source="host")
        if actor != "main" and self._store.read()["host"] != environment.name:
            raise ValueError("work item host mismatch")

    def snapshot(self):
        if self._store.actor != "main":
            raise PermissionDenied("main session required")
        data = self._store.read()
        fields = ("assignment_id", "parent", "status", "launch", "session_id", "thread_id", "bound_revision")
        assignments = {}
        for key, item in data["assignments"].items():
            record = {name: item[name] for name in fields if name in item}
            assignments[key] = record
        active = data["status"] not in ("complete", "cancelled") or any(
            item.get("host_cleanup") == "pending" for item in data["assignments"].values()
        )
        return {"assignments": assignments, "active": active,
                "main_threads": [main.get("thread_id") for main in data["main_history"]]}

    def entry_key(self, actor):
        if self._store.actor != "main":
            raise PermissionDenied("main session required")
        return self._store.entry_key(actor)

    def execute(self, request, *, request_id=None, check=False):
        if request.action not in ("status", "context", "host:launch", "bind", "receive"):
            raise ValueError("unsupported observation")
        return execute(self._store, request, request_id=request_id, check=check)
