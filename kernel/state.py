"""Mutable state scoped to one optimistic transaction."""

WORK_SCHEMA = 9


class Draft:
    def __init__(self, store, data, actor):
        self.store = store
        self.data = data
        self.actor = actor
        self.base_revision = data["revision"]
        self.state = data["state"]
        self.changes = []
        self.discarded = False

    def check_revision(self):
        self.store.check_revision(self.base_revision)

    def response(self, **result):
        header = {key: self.data[key] for key in ("revision", "status")}
        return {"work_id": self.data["id"], **header, **result}

    def changed(self, event, **details):
        self.data["revision"] = self.base_revision + 1
        self.changes.append({"event": event, **details})

    def discard(self):
        """Return the operation's response without writing the draft or a receipt."""
        self.discarded = True
