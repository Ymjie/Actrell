"""Values supplied to architecture hooks for one operation."""

from dataclasses import dataclass, field
from pathlib import Path

from ..kernel.errors import InvalidRequest


@dataclass(frozen=True)
class Reference:
    key: str
    name: str
    short: str
    version: int
    revision: int
    summary: str = ""

    @property
    def token(self):
        return f"{self.short}@{self.version}"

    def describe(self):
        return {"name": self.name, "ref": self.short, "summary": self.summary}


@dataclass(frozen=True)
class Context:
    instance_id: str
    data_dir: Path
    inputs: dict
    definition: dict
    state: dict
    records: dict
    revision: int
    mode: str
    phase: str | None = None
    request_id: str | None = None
    action: str | None = None
    values: dict = field(default_factory=dict)
    ref: str | None = None
    since: int | None = None
    offset: int = 0
    limit: int = 20
    observed_revision: int | None = None
    delivery: dict | None = None
    actor: dict | None = None
    task: dict | None = None
    tasks: dict = field(default_factory=dict)

    def resolve(self, value, candidates, *, field):
        """Resolve only within the architecture's eligible objects, under the write lock."""
        prefix, _, version = value.rpartition("@")
        short = prefix if version.isdecimal() else value
        named, by_short = [], []
        for item in candidates:
            if short == item.short:
                by_short.append(item)
            elif value == item.name:
                named.append(item)
        matches = by_short or named
        if not matches:
            raise InvalidRequest("找不到对应的业务对象", field=field, code="reference.unknown")
        if len(matches) > 1:
            raise InvalidRequest("引用不唯一", field=field, code="reference.ambiguous",
                                 candidates=[item.describe() for item in matches])
        item = matches[0]
        pinned = by_short and value != item.short
        observed = self.action is None or (self.observed_revision is not None and item.revision <= self.observed_revision)
        if (pinned and value != item.token) or (not pinned and not observed and item.revision != self.revision + 1):
            raise InvalidRequest("引用已变化，请核对当前内容", field=field, code="reference.stale",
                                 current=item.describe(), category="revision_conflict")
        return item

    @property
    def is_delivery(self):
        return self.action == "finish"
