"""Independent voting architecture."""

import shlex
from pathlib import Path

from ...kernel import Field, collect, names
from . import api

__all__ = [
    "name", "title", "summary", "version", "cost", "limits", "features", "required_features", "roles",
    "host_requirements", "inputs", "initial_state", "validate", "context", "commands",
    "automatic", "describe_action",
]

root = Path(__file__).parent
name = "vote"
title = "独立投票"
summary = "用固定选项收集投票，在达到法定人数后关闭。"
version = "1.0"
cost = "单工作项"
limits = "每个投票者只保留最后一次选择，关闭后不可修改。"
features = []
required_features = []
automatic = False
roles = {}
inputs = {
    "choice": Field(required=True, repeat=True, description="允许的投票选项"),
    "quorum": Field("int", default=1, description="关闭所需的最少投票数"),
}


def host_requirements(features):
    return set()


def initial_state(store, settings, args):
    state = {"choices": args["choice"], "quorum": args["quorum"], "votes": {}}
    validate(state)
    return state


def validate(state):
    choices = names(state.get("choices"), "choices")
    if len(choices) < 2 or len(set(choices)) != len(choices):
        raise ValueError("vote needs at least two distinct choices")
    if type(state.get("quorum")) is not int or state["quorum"] < 1:
        raise ValueError("quorum must be positive")
    votes = state.get("votes")
    if not isinstance(votes, dict) or any(choice not in choices for choice in votes.values()):
        raise ValueError("invalid vote state")


def context(work, *, brief=False):
    result = {"architecture": {key: work.architecture[key] for key in ("id", "version", "chosen_by", "reason")},
              "outcome": work.data["outcome"], "choices": work.state["choices"], "quorum": work.state["quorum"],
              "votes": len(work.state["votes"])}
    if not brief:
        result["instructions"] = (root / "roles/main.md").read_text(encoding="utf-8")
    return result


def describe_action(work, name, item, task):
    if name == "cast":
        item["params"]["choice"]["choices"] = list(work.state["choices"])
        item["examples"] = [shlex.join(["cast", "--voter", "A", "--choice", work.state["choices"][0]])]


commands = collect(api)
