"""Work and immutable result records inside one transaction draft."""

from datetime import datetime, timezone
from uuid import uuid4

from ..kernel.errors import InvalidRequest, InvalidState, issue
from ..kernel.values import plain

ACTIVE = {"queued", "ready", "running", "blocked", "review"}


def record(doc, intent, name, before, after, request, reviewer=None):
    log = doc["history"]
    ref = f"H{len(log) + 1}"
    entry = {"ref": ref, "intent": intent, "name": name, "before": before, "after": after,
             "participant": request["participant"], "basis": request["basis"], "reviewer": reviewer,
             "reason": request.get("reason") or request.get("rationale") or issue("change.registered", intent=intent, name=name),
             "time": datetime.now(timezone.utc).isoformat(), "revision": doc.get("revision", 0) + 1}
    log[ref] = plain(entry)
    return ref


def ticket(work):
    view = {key: value for key, value in work.items() if key not in ("issued", "extra", "instructions", "spec", "requested")}
    return plain(view)


class Ledger:
    def __init__(self, document):
        self.works = document["works"]
        self.results = document["results"]

    def move(self, work, status):
        if status not in ("running", "blocked"):
            work.pop("claim", None)
        if status != "blocked":
            work.pop("reason", None)
        work["status"] = status

    def create(self, proposal):
        work_id = f"W{len(self.works) + 1}"
        work = {**proposal, "work_id": work_id, "results": []}
        self.works[work_id] = work
        self.move(work, "queued")
        return work

    def renew(self, work):
        token = "c-" + uuid4().hex
        work.setdefault("issued", []).append(token)
        work["claim"] = token
        return token

    def find(self, claim):
        if isinstance(claim, str) and claim:
            for work in self.works.values():
                if work.get("claim") == claim:
                    return work
        raise InvalidState("unknown or expired claim", code="claim.expired", field="claim")

    def control(self, work, command, reason):
        if command == "release":
            work.pop("participant", None)
            self.move(work, "ready")
        elif command == "block" and isinstance(reason, str) and reason.strip():
            self.move(work, "blocked")
            work["reason"] = reason
        elif command == "resume" and work["status"] == "blocked":
            self.move(work, "running")
        else:
            raise InvalidRequest("expected release, block with reason, or resume of blocked work")
        return ticket(work)

    def record(self, work, values):
        result_id = f"R{len(self.results) + 1}"
        result = {"result_id": result_id, "work_id": work["work_id"], "kind": work["kind"],
                  "version": len(work["results"]) + 1, "author": work["participant"], "values": plain(values)}
        self.results[result_id] = result
        work["results"].append(result_id)
        return result
