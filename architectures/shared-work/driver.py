"""This architecture owns its team limits, work board and fact history."""

from ..receipts import TeamDriver
from . import factgraph
from .board import work


class Implementation(TeamDriver):
    def __init__(self, settings):
        super().__init__(settings)
        self.limit = settings.get("max_members")
        if self.limit is not None and (type(self.limit) is not int or self.limit < 1):
            raise ValueError("max_members must be a positive integer")
        self.member_delegation = settings.get("member_delegation", False)
        if type(self.member_delegation) is not bool:
            raise ValueError("member_delegation must be a boolean")

    def receive_outputs(self):
        return self.member_delegation

    def limits(self):
        active = sum(item.status in ("prepared", "bound") for item in self.kernel.assignments.values())
        return {"max_members": self.limit, "project_slots": None if self.limit is None else self.limit - active}

    def authorize(self, action, details):
        super().authorize(action, details)
        if action != "delegate":
            return
        if self.kernel.identity == "member" and not self.member_delegation:
            raise ValueError("request assistance with work offer or work message main")
        remaining = self.limits()["project_slots"]
        if remaining is not None and remaining <= 0:
            raise ValueError("team at max_members capacity")

    def gaps(self, phase, members, deliver):
        gaps = super().gaps(phase, members, deliver)
        for item in self.state.get("board", {}).get("items", {}).values():
            if item["state"] != "done" and (item["kind"] == "challenge" or item["owner"]):
                gaps.append(f"unresolved {item['kind']}: {item['id']}")
        return gaps

    def workspace(self, arguments):
        board = self.state.get("board", {"items": {}, "events": []})
        result = work(board, self.kernel, arguments)
        if "action" in result:
            self.state["board"] = board
        return result

    def observe(self, event, details):
        if event not in ("returned", "withdrawn", "cancelled") or "board" not in self.state:
            return
        board = self.state["board"]
        for item in board["items"].values():
            if item["state"] == "claimed" and (event == "cancelled" or item["owner"] == details["id"]):
                item.update(state="open", owner=None)
                board["events"].append({"action": "released", "actor": "main", "item": item["id"]})

    def commands(self):
        commands = super().commands()
        item = self.kernel.assignments.get(self.kernel.actor_id)
        if not item or item.writable:
            commands.update(facts=self.facts, questions=self.questions)
        return commands

    def prepare(self, request):
        return super().prepare(request) or {"sharing": "append-only"}

    def facts(self, arguments):
        records = self.state.get("facts", [])
        result = factgraph.main(arguments, records=records, actor=self.kernel.actor_id)
        if records:
            self.state["facts"] = records
        return result

    def questions(self, arguments):
        if arguments:
            raise ValueError("use coord questions")
        return factgraph.list_open_questions(self.state.get("facts", []))
