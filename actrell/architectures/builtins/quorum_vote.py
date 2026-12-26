"""Voting policy over an open, replaceable collection."""

from ... import action
from ...atoms import collection

name = "quorum-vote"
version = "2.0"
used_atoms = (collection,)
description = "在固定选项中投票，每人可改票，达到人数门槛后可手动封票。"
instructions = "按实际投票登记或改票。达到法定人数后可选择封票，按需从 tally 引用查看票数。"
authoring = "ballots 收集每人的最新选择。用 voting(state)、can_close(state)、tally(state) 查询，按需给 close 增加条件。"


def initial_state(choices: list[str], quorum: int = 1):
    return {"choices": choices, "ballots": collection.new(minimum=quorum, replace=True)}


def validate(state):
    choices = state["choices"]
    if len(choices) < 2 or len(set(choices)) != len(choices) or any(not choice.strip() for choice in choices):
        raise ValueError("provide at least two distinct, nonempty choices")
    if any(choice not in choices for choice in collection.entries(state["ballots"]).values()):
        raise ValueError("invalid vote state")


def context(state):
    progress = collection.progress(state["ballots"])
    return {"choices": state["choices"], "quorum": progress["minimum"],
            "total": progress["count"], "closed": progress["sealed"]}


def voting(state):
    return not state["ballots"]["sealed"]


def can_close(state):
    return voting(state) and collection.ready(state["ballots"])


def sample_vote(state):
    return [{"voter": "Alice", "choice": state["choices"][0]}]


@action(group="投票", available=voting, examples=sample_vote)
def cast(state, voter: str, choice: str):
    """登记一票。相同投票者再次投票会替换原选择，选项见当前上下文。"""
    if choice not in state["choices"]:
        raise ValueError("expected a listed choice")
    total = collection.put(state["ballots"], voter, choice)
    return {"voter": voter, "choice": choice, "total": total}


@action(group="投票", read_only=True)
def tally(state):
    """统计所有选项的票数。"""
    counts = dict.fromkeys(state["choices"], 0)
    votes = collection.entries(state["ballots"])
    for choice in votes.values():
        counts[choice] += 1
    return {"counts": counts, "total": len(votes), "closed": not voting(state)}


@action(group="投票", available=can_close)
def close(state, reason: str | None = None):
    """达到法定人数后封票，可附上原因。"""
    collection.seal(state["ballots"])
    if reason:
        state["reason"] = reason
    return tally(state)


def advance(state, flow):
    forms = {"vote": flow.form("cast", choices={"choice": state["choices"]})}
    if can_close(state):
        forms["close"] = flow.form("close")
    flow.offer("ballot", "登记实际选择或决定是否封票", forms, details=tally(state))


def references(state):
    return {"tally": tally(state)}


def completion(state):
    if not voting(state):
        return tally(state)
