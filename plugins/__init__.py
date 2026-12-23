"""Public driver interface and JSON helpers for collaboration architecture plugins."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..core.declarations import CatalogError, read_json
from ..core.storage import write_json

__all__ = ["Driver", "read_json", "write_json"]


class Driver:
    """Optional behavior supplied by an installed architecture, never by a task."""

    def __init__(self, settings: dict[str, Any]):
        self.settings = settings
        self.actor_id = "main"
        self.state: dict[str, Any] = {}
        self.goal: dict[str, Any] = {}
        self.current: Callable[[list[str]], bool]
        self.current_evidence: Callable[[dict[str, Any]], bool]

    def additional_inputs(self, request: dict) -> list[str]:
        """References a policy requests for a bound assignment after a coordination action."""
        return []

    def exit_gaps(self, goal: dict, accepted: set[str], carry: list[str]) -> list[str]:
        """Check stage-local obligations before sealing this instance."""
        return []

    def limits(self, goal: dict) -> dict:
        return {}

    def describe_role(self, role: str, identity: str) -> dict:
        """Optional constraints for the assigning session before it prepares an assignment."""
        return {}

    def receive_outputs(self) -> bool:
        """Permit a member to consume references accepted from direct children."""
        return False

    def authorize(self, action: str, actor: dict, goal: dict, details: dict) -> None:
        """Raise ValueError to deny an action. Inputs are detached observations."""

    def observe(self, event: str, goal: dict, details: dict) -> None:
        """React to an activation, assignment, result, or lifecycle transition."""

    def gaps(self, goal: dict, accepted: set[str], deliver: list[str]) -> list[str]:
        """Architecture-specific conditions for accepting the goal."""
        return []

    def acceptance(self, goal: dict, accepted: set[str], deliver: list[str], *, phase: str, delivery_ids: list[str]) -> dict:
        """Decide acceptance. Optional fields select evidence, versions, receipts and assignments to close."""
        checks = self.exit_gaps if phase == "exit" else self.gaps
        return {"gaps": checks(goal, accepted, deliver)}

    def workspace(self, actor: dict, goal: dict, arguments: list[str]) -> dict:
        raise CatalogError("this architecture has no shared workspace")

    def commands(self) -> dict[str, Callable[[list[str]], Any]]:
        return {}

    def prepare(self, request: dict[str, Any]) -> dict[str, Any]:
        return {}

    def validate(self, request: dict[str, Any], reply: dict[str, Any]) -> None:
        """Raise ValueError when an architecture-specific constraint fails."""
