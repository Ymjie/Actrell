"""Lazily project records behind a read-only mapping."""

from collections.abc import Mapping
from types import MappingProxyType


def index(records, project):
    return MappingProxyType(Index(records, project))


class Index(Mapping):
    def __init__(self, records, project):
        self._records = records
        self._project = project
        self._cache = {}

    def __len__(self):
        return len(self._records)

    def __iter__(self):
        return iter(self._records)

    def __getitem__(self, key):
        if key not in self._cache:
            self._cache[key] = self._project(self._records[key])
        return self._cache[key]
