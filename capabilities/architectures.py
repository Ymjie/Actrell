"""Public contract for Trellis architectures."""

from typing import TypedDict

from ..kernel.contracts import Change, Decision, Driver as BaseDriver, Kernel, Operation, Request, State
from .evidence.selection import Selection

ARCHITECTURE_API = 6
__all__ = ["ARCHITECTURE_API", "Change", "Decision", "Driver", "Kernel", "Operation", "Request", "Selection", "State"]


class Acceptance(TypedDict, total=False):
    gaps: list[str]
    evidence: list[str]
    versions: list[str]
    receipts: list[str]


class Driver(BaseDriver):
    def acceptance(self, view: Kernel, selection: Selection) -> Acceptance:
        return {}
