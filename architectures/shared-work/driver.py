"""Shared implementation teams coordinate through an append-only fact store."""
import argparse
import json
from pathlib import Path

from trellis.architecture import Driver
from trellis.operations import write_json
from . import factgraph
from .board import work


class Implementation(Driver):
    def __init__(self, settings):
        super().__init__(settings)
        name = settings.get("facts", factgraph.DEFAULT_GRAPH)
        if not isinstance(name, str) or not name or Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("facts must be a run-relative file path")
        self.graph = name
        self.limit = settings.get("max_members")
        if self.limit is not None and (type(self.limit) is not int or self.limit < 1):
            raise ValueError("max_members must be a positive integer")
        self.member_delegation = settings.get("member_delegation", False)
        if type(self.member_delegation) is not bool:
            raise ValueError("member_delegation must be a boolean")

    def authorize(self, action, actor, goal, details):
        if action != "delegate":
            return
        if details.get("identity") == "reviewer" and details.get("output_dir"):
            raise ValueError("independent reviewer is read-only")
        if actor["identity"] == "member" and not self.member_delegation:
            raise ValueError("request assistance with work offer or work message main")
        active = [a for a in goal["assignments"].values() if a["status"] in ("prepared", "bound")]
        if self.limit is not None and len(active) >= self.limit:
            raise ValueError("team at max_members capacity")

    def gaps(self, goal, accepted, deliver):
        gaps = []
        if self.directory and (self.directory / "board.json").exists():
            board = json.loads((self.directory / "board.json").read_text(encoding="utf-8"))
            gaps.extend(f"unresolved {item['kind']}: {item['id']}" for item in board["items"].values()
                        if item["state"] != "done" and (item["kind"] == "challenge" or item["owner"]))
        if "delegation" in goal["features"]:
            if not any(goal["assignments"][key]["identity"] == "member" for key in accepted):
                gaps.append("delegation needs a current accepted member receipt")
        if "independent-review" in goal["features"]:
            reviews = [goal["assignments"][key] for key in accepted if goal["assignments"][key]["identity"] == "reviewer"]
            checked = {key for review in reviews for key in review["inputs"]}
            if not reviews or set(deliver) - checked:
                gaps.append("independent-review needs a current accepted reviewer receipt")
        return gaps

    def workspace(self, actor, goal, arguments):
        if self.directory is None:
            raise ValueError("work needs a persistent goal")
        return work(self.directory / "board.json", actor, goal, arguments)

    def observe(self, event, goal, details):
        if self.directory is None or event not in ("returned", "withdrawn", "cancelled"):
            return
        path = self.directory / "board.json"
        if path.exists():
            board = json.loads(path.read_text(encoding="utf-8"))
            for item in board["items"].values():
                if item["state"] == "claimed" and (event == "cancelled" or item["owner"] == details["id"]):
                    item.update(state="open", owner=None)
                    board["events"].append({"action": "released", "actor": "main", "item": item["id"]})
            write_json(path, board)

    def commands(self):
        return {"facts": self.facts, "questions": self.questions}

    def services(self):
        return {"factgraph": factgraph}

    def prepare(self, request):
        if self.directory is not None:
            if request["identity"] == "reviewer":
                return {"sharing": "independent", "commands": []}
            commands = ["work"]
            if request["output_dir"]:
                commands.extend(("facts", "questions"))
            return {"sharing": "append-only", "commands": commands}
        return {"facts": self.graph, "sharing": "append-only"}

    def facts(self, arguments):
        if self.directory is not None:
            if not arguments or arguments[0] not in ("add", "list", "search", "show", "update", "--help"):
                raise ValueError("goal facts uses its own file, select add/list/search/show/update")
            return factgraph.main(arguments, default_graph=str(self.directory / "facts.jsonl"), actor=self.actor_id)
        return factgraph.main(arguments, default_graph=self.graph)

    def questions(self, arguments):
        parser = argparse.ArgumentParser(prog="questions")
        if self.directory is None:
            parser.add_argument("--run-dir", type=Path, required=True)
        args = parser.parse_args(arguments)
        if self.directory is None:
            items = factgraph.list_open_questions(args.run_dir.expanduser().resolve(), self.graph)
        else:
            items = factgraph.list_open_questions(self.directory, "facts.jsonl")
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return 0
