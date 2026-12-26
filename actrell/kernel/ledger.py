"""Work and immutable result records inside one transaction draft."""

from uuid import uuid4

from .contracts import template
from .errors import InvalidRequest, InvalidState, RevisionConflict
from .values import plain

ACTIVE = {"queued", "ready", "running", "blocked", "review"}


def memory(document, memory_id, content=None, version=None):
    records = document["memories"]
    if memory_id is not None and (not isinstance(memory_id, str) or memory_id not in records):
        raise InvalidRequest("unknown memory", field="memory_id")
    if content is None:
        if memory_id is None or version is not None:
            raise InvalidRequest("supply content to create or update a memory")
        return plain(records[memory_id])
    if not isinstance(content, str):
        raise InvalidRequest("expected Markdown text", field="content")
    if memory_id is None:
        if version is not None:
            raise InvalidRequest("omit version when creating memory")
        memory_id = "m-" + uuid4().hex
        version = 0
    else:
        current = records[memory_id]["version"]
        if type(version) is not int:
            raise InvalidRequest("supply current memory version", field="version")
        if current != version:
            raise RevisionConflict(version, current)
    row = {"memory_id": memory_id, "version": version + 1, "content": content}
    records[memory_id] = row
    return plain(row)


def ticket(work):
    view = {key: work[key] for key in ("work_id", "objective", "requirements", "materials", "acceptance",
                                       "kind", "inputs", "details", "status", "review", "claim",
                                       "reason", "results") if key in work}
    if work["status"] == "queued":
        view["submission"] = work["submission"]
    view["forms"] = {name: {"fields": form["fields"], "description": form["description"],
                            "template": template(form["fields"]), "continues": form["more"]}
                     for name, form in work["forms"].items()}
    return plain(view)


class Ledger:
    def __init__(self, document):
        self.works = document["works"]
        self.results = document["results"]
        self.events = document["events"]

    def move(self, work, status):
        if status not in ("running", "blocked"):
            work.pop("claim", None)
        if status != "blocked":
            work.pop("reason", None)
        work["status"] = status
        self.events.append({"work_id": work["work_id"], "status": status})
        del self.events[:-20]

    def create(self, objective, *, requirements=(), materials=(), acceptance=(), review=False,
               submission=None, kind=None, inputs=None, key=None):
        if not isinstance(objective, str) or not objective.strip():
            raise InvalidRequest("expected a nonempty objective", field="objective")
        work_id = f"W{len(self.works) + 1}"
        work = plain({"work_id": work_id, "objective": objective, "requirements": requirements,
                      "materials": materials, "acceptance": acceptance, "review": review,
                      "kind": kind, "inputs": inputs or {}, "key": key, "forms": {},
                      "submission": submission or {}, "results": []})
        self.works[work_id] = work
        self.move(work, "queued")
        return work

    def ready(self, work, forms, details=None):
        if work["status"] != "queued" or not forms:
            raise InvalidState("expected queued work and at least one form")
        work["forms"] = plain(forms)
        work["details"] = plain(details)
        self.move(work, "ready")

    def renew(self, work):
        token = "c-" + uuid4().hex
        work.setdefault("issued", []).append(token)
        work["claim"] = token
        return token

    def claim(self, limit=None, work_id=None):
        if limit is not None and (type(limit) is not int or limit < 1):
            raise InvalidRequest("expected a positive limit", field="limit")
        if work_id is not None and (not isinstance(work_id, str) or work_id not in self.works):
            raise InvalidRequest("unknown work", field="work_id")
        candidates = [self.works[work_id]] if work_id else self.works.values()
        claimed = []
        for work in candidates:
            if work["status"] != "ready":
                continue
            self.renew(work)
            self.move(work, "running")
            claimed.append(ticket(work))
            if len(claimed) == limit:
                break
        if work_id and not claimed:
            raise InvalidState("work is not ready")
        return claimed

    def find(self, claim):
        if isinstance(claim, str) and claim:
            for work in self.works.values():
                if work.get("claim") == claim:
                    return work
        raise InvalidState("unknown or expired claim")

    def control(self, work, command, reason):
        if command == "release":
            self.move(work, "ready")
        elif command == "block" and isinstance(reason, str) and reason.strip():
            self.move(work, "blocked")
            work["reason"] = reason
        elif command == "resume" and work["status"] == "blocked":
            self.move(work, "running")
        else:
            raise InvalidRequest("expected release, block with reason, or resume of blocked work")
        return ticket(work)

    def record(self, work, form, values, author):
        result_id = f"R{len(self.results) + 1}"
        result = {"result_id": result_id, "work_id": work["work_id"], "form": form,
                  "version": len(work["results"]) + 1, "author": author, "values": plain(values)}
        self.results[result_id] = result
        work["results"].append(result_id)
        return result
