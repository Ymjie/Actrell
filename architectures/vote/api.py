"""The public functions of the independent voting architecture."""

from ...kernel import action
from ...kernel.interfaces import overview


@action(group="投票", mode="read", public=True)
def context(work, brief: bool = False):
    """读取投票选项、法定人数和当前状态。"""
    return work.response(**overview(work, work.model.context(work, brief=brief)))


@action(group="投票", mode="read", public=True)
def tally(work):
    """按选项统计当前投票。"""
    counts = {choice: 0 for choice in work.state["choices"]}
    for choice in work.state["votes"].values():
        counts[choice] += 1
    return work.response(counts=counts, total=sum(counts.values()), closed=work.data["status"] == "complete")


@action(group="投票")
def cast(work, voter: str, choice: str):
    """登记或替换一个投票者的选择。

    Example: cast --voter A --choice agree
    """
    if work.data["status"] == "complete":
        raise ValueError("vote is closed")
    if choice not in work.state["choices"]:
        raise ValueError("unknown vote choice")
    votes = work.state["votes"]
    if votes.get(voter) != choice:
        votes[voter] = choice
        work.changed("vote", voter=voter, choice=choice)
    return work.response(voter=voter, choice=choice, total=len(votes))


@action(group="投票", fields={"reason": {"positional": True}})
def close(work, reason: str):
    """达到法定人数后关闭投票。"""
    if len(work.state["votes"]) < work.state["quorum"]:
        raise ValueError("quorum has not been reached")
    work.data["status"] = "complete"
    work.state["reason"] = reason
    work.changed("closed", reason=reason)
    return work.response(closed=True, reason=reason)
