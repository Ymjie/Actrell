"""Verify the voting roll, current ballots and the chair's exact count."""

from actrell import ConstraintViolation


def require(condition, field, message):
    if not condition:
        raise ConstraintViolation(field, message)


def validate_definition(ctx):
    d = ctx.definition
    require(set(d.inputs) == {"topic", "choices", "voters", "quorum"}, "inputs", "按原文登记四个参数")
    require(set(d.roles) == {"投票人", "主持人"} and not d.dynamic_roles, "roles", "只有投票人和主持人两种固定角色")
    require(set(d.kinds) == {"vote", "close"} and not d.open, "kinds", "仅允许 vote 和 close")
    require(d.completion.final == "close", "completion.final", "由 close 封票")
    require(d.roles["投票人"].get("participants") == "voters", "roles.投票人.participants", "绑定 voters")
    for kind, role, field, expected in (("vote", "投票人", "choice", "string"), ("close", "主持人", "tally", "object")):
        spec = d.kinds[kind]
        require(spec.get("role") == role and field in spec.submission and not spec.review,
                "kinds." + kind, f"请绑定{role}并要求提交 {field}，无需复核")
        data = spec.submission[field]
        require(data.get("type") == expected and data.required and field not in spec.bind,
                f"kinds.{kind}.submission.{field}", f"{field} 应由本人填写，类型为 {expected}")
    tally_field = d.kinds.close.submission.tally
    require("fields" not in tally_field, "kinds.close.submission.tally",
            "计票表按本次候选项名称索引票数，使用动态键的 object")
    vote = d.kinds.vote
    require(vote.get("key") == "$participant" and vote.replace, "kinds.vote.key", "按 $participant 替换")


def validate_activation(ctx):
    for field, minimum in (("voters", 1), ("choices", 2)):
        values = ctx.inputs.get(field)
        require(isinstance(values, tuple) and len(values) >= minimum and
                all(isinstance(x, str) and x.strip() == x and x for x in values) and
                len(set(values)) == len(values), field, f"提供至少 {minimum} 个不同的有效名称")
    topic = ctx.inputs.get("topic")
    require(isinstance(topic, str) and topic and topic.strip() == topic, "topic", "提供有效议题")
    quorum = ctx.inputs.get("quorum")
    require(type(quorum) is int and 1 <= quorum <= len(ctx.inputs.voters), "quorum", "人数须在名单范围内")


def tally(ctx, state):
    counts = dict.fromkeys(ctx.inputs.choices, 0)
    for voter, ref in state.current.get("vote", {}).items():
        ballot = ctx.results[ref]
        require(voter in ctx.inputs.voters and ballot.author == voter, "participant", "仅接受名单内本人投票")
        counts[ballot["values"]["choice"]] += 1
    return counts


def validate_proposal(ctx):
    require(not ctx.work.review, "review", "投票和封票无需复核")
    require(not ctx.state.final, "kind", "已经封票")
    if ctx.work.kind == "close":
        require(sum(tally(ctx, ctx.state).values()) >= ctx.inputs.quorum, "kind", "有效人数不足，请继续投票")


def validate_submission(ctx):
    if ctx.work.kind == "vote":
        require(ctx.submission.get("choice") in ctx.inputs.choices, "choice", f"请选择 {list(ctx.inputs.choices)}")
    else:
        counts = tally(ctx, ctx.state)
        actual = ctx.submission.get("tally")
        require(actual == counts and all(type(n) is int for n in actual.values()), "tally", f"请核对票数 {counts}")


def validate_state(ctx):
    counts = tally(ctx, ctx.proposed_state)
    ref = ctx.proposed_state.final
    if ref:
        require(ctx.results[ref]["values"]["tally"] == counts, "tally", "封票与当前票数不符")


def check_completion(ctx):
    missing = ctx.inputs.quorum - sum(tally(ctx, ctx.state).values())
    return [f"还需 {missing} 名投票人"] if missing > 0 else []
