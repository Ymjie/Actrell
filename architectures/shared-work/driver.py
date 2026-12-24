"""Shared board, append-only facts, delegation limits and optional review."""

from trellis.capabilities.architectures import Decision

from ..policies.review import TeamDriver
from . import board, factgraph

FACTS = {"add-fact", "update-fact", "facts", "questions"}


def limits(view):
    maximum = view.settings.get("max_members")
    if maximum is not None and (type(maximum) is not int or maximum < 1):
        raise ValueError("max_members must be a positive integer")
    if type(view.settings.get("member_delegation", False)) is not bool:
        raise ValueError("member_delegation must be a boolean")
    remaining = None
    if maximum is not None:
        active = sum(item.status in ("prepared", "bound") for item in view.ext("delegation").assignments.values())
        remaining = max(0, maximum - active)
    return {"max_members": maximum, "project_slots": remaining}


def delegation_issue(view, capacity):
    if view.identity == "member" and not view.settings.get("member_delegation"):
        return "request assistance with coord:offer or coord:message"
    if capacity["project_slots"] == 0:
        return "team at max_members capacity"
    return None


class Implementation(TeamDriver):
    def guidance(self, view):
        guide = super().guidance(view)
        if view.identity == "reviewer":
            return guide
        guide["limits"] = limits(view)
        actions = set(guide.get("actions", view.permissions))
        if issue := delegation_issue(view, guide["limits"]):
            actions.discard("delegate")
            guide["wait"] = issue
        if view.identity == "member" and not view.ext("delegation").assignments[view.actor_id].writable:
            actions.difference_update("coord:" + name for name in FACTS)
        guide["actions"] = sorted(actions)
        return guide

    def decide(self, view, request):
        if request.action == "delegate" and (issue := delegation_issue(view, limits(view))):
            return Decision(denial=issue)
        action = request.action.removeprefix("coord:")
        if action in board.ACTIONS:
            return Decision(board.decide(view, action, request.params))
        if action in FACTS:
            if view.identity == "member" and not view.ext("delegation").assignments[view.actor_id].writable:
                return Decision(denial="read-only assignment")
            if action in ("facts", "questions"):
                return Decision(factgraph.query(view, action, request.params))
            return Decision(factgraph.revise(view, action, request.params))
        return super().decide(view, request)

    def observe(self, view, changes):
        state = super().observe(view, changes)
        for change in changes:
            if change.event in ("returned", "withdrawn", "closed", "cancelled"):
                board.release_claims(state, change.details.get("id"))
            if change.event != "coord":
                continue
            action = change.details["action"].removeprefix("coord:")
            result = change.details["result"]
            if action in board.ACTIONS:
                board.append(state, result)
            elif action in ("add-fact", "update-fact"):
                state["facts"] = [*state.get("facts", ()), *result]
        return state

    def acceptance(self, view, selection):
        result = super().acceptance(view, selection)
        for item in view.state.get("board", {}).get("items", {}).values():
            if item["state"] != "done" and (item["kind"] == "challenge" or item["owner"]):
                result["gaps"].append(f"unresolved {item['kind']}: {item['id']}")
        return result
