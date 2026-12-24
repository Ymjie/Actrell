from collections.abc import Mapping
from dataclasses import dataclass

from ..assembly.index import index


@dataclass(frozen=True, slots=True)
class Artifact:
    actor: str
    original: bool
    in_stage: bool
    sources: tuple[str, ...]
    digest: str
    format: str
    previous: str | None
    stage_id: str


@dataclass(frozen=True, slots=True)
class Provenance:
    expected: tuple[str, ...]
    artifacts: Mapping[str, Artifact]


def project(work):
    state = work.ext("provenance")
    versions = state["artifacts"] if "provenance" in work.uses else {}

    def artifact(item):
        return Artifact(
            item["actor"], item["original"], work.artifacts.in_stage(item), tuple(item["sources"]),
            item["digest"], item["format"], item["previous"], item["stage"],
        )

    return Provenance(tuple(state["expected"]), index(versions, artifact))


def accepted(work, ref):
    item = work.artifacts.items.get(ref) if "provenance" in work.uses else None
    return item is not None and work.artifacts.received(item) and not work.artifacts.stale([ref])
