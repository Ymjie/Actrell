from dataclasses import dataclass

from . import facts


@dataclass(frozen=True, slots=True)
class Evidence:
    evidence_id: str
    criterion: str | None
    revision: int
    basis: str
    refs: tuple[str, ...]
    receipt: str | None
    actor: str
    stage_id: str


@dataclass(frozen=True, slots=True)
class Support:
    criteria: tuple[str, ...]
    user_criteria: tuple[str, ...]
    evidence: tuple[Evidence, ...]


def records(work):
    return work.ext("evidence")["evidence"] if "evidence" in work.uses else ()


def project(work):
    entries = tuple(
        Evidence(item["evidence_id"], item["criterion"], item["revision"], item["basis"], tuple(item["refs"]),
                 item["receipt"], item["actor"], item["stage"])
        for item in records(work)
    )
    return Support(tuple(work.criteria), tuple(work.ext("evidence")["criteria"]), entries)


def issue(work, key):
    item = next((item for item in records(work) if item["evidence_id"] == key), None)
    return facts.evidence_issue(work, item)
