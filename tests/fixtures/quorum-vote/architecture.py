"""The roster, ballots and tally live entirely in the architecture."""

from actrell import InvalidRequest


def initialize(ctx):
    for field in ("choices", "voters"):
        names = ctx.inputs[field]
        if len(set(names)) != len(names) or any(not n or n.strip() != n for n in names):
            raise InvalidRequest("使用唯一、首尾无空白的名称", field=field)
    if ctx.inputs["quorum"] > len(ctx.inputs["voters"]):
        raise InvalidRequest("最低人数超出名单", field="quorum")
    ctx.state["votes"] = {}


def observe(ctx):
    return {"votes": ctx.state["votes"], "actions": {"vote": {
        "voter": {"enum": ctx.inputs["voters"]}, "choice": {"enum": ctx.inputs["choices"]}}}}


def act(ctx):
    ctx.state["votes"][ctx.values["voter"]] = ctx.values["choice"]
    return {"count": len(ctx.state["votes"])}


def evaluate(ctx):
    ballots = ctx.state["votes"]
    if len(ballots) < ctx.inputs["quorum"]:
        return ["尚未达到最低人数"]
    if ctx.action == "finish":
        tally = {choice: list(ballots.values()).count(choice) for choice in ctx.inputs["choices"]}
        if tally != ctx.values["tally"]:
            return ["请逐项核对计票表，包含零票项"]
    return []
