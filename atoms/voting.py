"""A small, self-contained voting architecture."""

from .. import action

name = "voting"
version = "1.0"
description = "在固定选项中投票，达到法定人数后关闭。"
authoring = (
    "状态包含 choices、quorum、votes（投票人到选择）、closed，封票时可附 reason。"
    "查询 voting(state)、can_close(state)、tally(state)。用 guards 给 close 增加条件。"
)
instructions = "用 cast 登记或修改选择，tally 查看票数，达到法定人数后可用 close 封票。"


def initial_state(choices: list[str], quorum: int = 1):
    return {"choices": choices, "quorum": quorum, "votes": {}, "closed": False}


def validate(state):
    choices = state["choices"]
    if len(choices) < 2 or len(set(choices)) != len(choices) or any(not choice.strip() for choice in choices):
        raise ValueError("provide at least two distinct, nonempty choices")
    if type(state["quorum"]) is not int or state["quorum"] < 1:
        raise ValueError("quorum must be positive")
    if type(state["closed"]) is not bool or any(choice not in choices for choice in state["votes"].values()):
        raise ValueError("invalid vote state")


def context(state):
    return {"choices": state["choices"], "quorum": state["quorum"],
            "total": len(state["votes"]), "closed": state["closed"]}


def voting(state):
    return not state["closed"]


def can_close(state):
    return voting(state) and len(state["votes"]) >= state["quorum"]


def sample_vote(state):
    return [{"voter": "Alice", "choice": state["choices"][0]}]


@action(group="投票", available=voting, examples=sample_vote)
def cast(state, voter: str, choice: str):
    """登记一票。相同投票者再次投票会替换原选择，选项见当前上下文。"""
    if not voter.strip() or choice not in state["choices"]:
        raise ValueError("expected a voter and a listed choice")
    state["votes"][voter] = choice
    return {"voter": voter, "choice": choice, "total": len(state["votes"])}


@action(group="投票", read_only=True)
def tally(state):
    """统计所有选项的票数。"""
    counts = dict.fromkeys(state["choices"], 0)
    for choice in state["votes"].values():
        counts[choice] += 1
    return {"counts": counts, "total": len(state["votes"]), "closed": state["closed"]}


@action(group="投票", available=can_close)
def close(state, reason: str | None = None):
    """达到法定人数后封票，可附上原因。"""
    state["closed"] = True
    if reason:
        state["reason"] = reason
    return tally(state)
