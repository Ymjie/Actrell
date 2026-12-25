"""Independent voting architecture."""

from pathlib import Path

from ...kernel import Field, collect
from . import api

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


def initial_state(settings, args):
    choices = args["choice"]
    if len(choices) < 2 or len(set(choices)) != len(choices):
        raise ValueError("vote needs at least two distinct choices")
    if args["quorum"] < 1:
        raise ValueError("quorum must be positive")
    return {"choices": choices, "quorum": args["quorum"], "votes": {}}


def validate(data):
    state = data.get("state")
    if not isinstance(state, dict) or not isinstance(state.get("choices"), list) or not isinstance(state.get("votes"), dict):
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


commands = collect(api)
