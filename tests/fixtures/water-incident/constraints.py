"""Cross-record checks for laboratories, budget, thresholds and closure."""

from statistics import median

from actrell import ConstraintViolation

ROSTERS = ("指挥长名单", "采样员名单", "实验室名单", "研判员名单", "处置组名单", "核验员名单")


def require(condition, field, message):
    if not condition:
        raise ConstraintViolation(field, message)


def order(ref):
    return int(ref[1:])


def current(ctx, kind):
    refs = ctx.proposed_state.current.get(kind, {}).values()
    return {ctx.results[ref]["values"]["区域"]: (ref, ctx.results[ref]["values"]) for ref in refs}


def validate_activation(ctx):
    people = [name for key in ROSTERS for name in ctx.inputs[key]]
    require(len(people) == len(set(people)), "名单", "各岗位名单不得重叠")
    require(len(ctx.inputs["实验室名单"]) >= 2, "实验室名单", "至少两家实验室")
    require(len(set(ctx.inputs["区域"])) == len(ctx.inputs["区域"]) > 0, "区域", "区域须非空且不重复")


def validate_role(ctx):
    if ctx.role["name"] == "处置组":
        others = {name for key in ROSTERS if key != "处置组名单" for name in ctx.inputs[key]}
        require(others.isdisjoint(ctx.role["participants"]), "participants", "处置组不得兼任其他岗位")


def validate_change(ctx):
    if ctx.change["intent"] in ("business", "role"):
        require(ctx.change["by"] in ctx.inputs["指挥长名单"], "by", "仅指挥长可以提出")


def readings(ctx, data):
    rows = []
    for index, ref in enumerate(data["检测"]):
        require(ctx.results[ref]["kind"] == "检测", f"检测[{index}]", "须引用检测成果")
        rows.append(ctx.results[ref]["values"])
    samples = {row["样本"] for row in rows}
    require(len(samples) == 1, "检测", "须来自同一批次")
    sample = samples.pop()
    require(ctx.results[sample]["values"]["区域"] == data["区域"], "检测", "检测区域不符")
    # The result key admits one assay per laboratory and batch, and the contract asks for two.
    values = [row["浓度"] for row in rows]
    require(max(values) - min(values) <= max(values) * 0.2 or len(rows) >= 3, "检测", "结果分歧超过两成，须有第三家实验室")
    require(data["中位值"] == median(values), "中位值", f"应为 {median(values)}")
    return sample


def validate_submission(ctx):
    data, kind = ctx.submission, ctx.work.kind
    if "区域" in data:
        require(data["区域"] in ctx.inputs["区域"], "区域", "不在受影响区域内")
    if kind == "采样":
        require(data["批次"] == f"{data['区域']}/{data['轮次']}", "批次", "格式为 区域/轮次")
    elif kind == "检测":
        sample = ctx.results[data["样本"]]
        expected = f"{sample['values']['批次']}/{data['实验室']}"
        require(data["检测编号"] == expected, "检测编号", f"应为 {expected}")
    elif kind == "研判":
        readings(ctx, data)
        verdict = "超标" if data["中位值"] > data["限值"] else "达标"
        require(data["结论"] == verdict, "结论", f"应为 {verdict}")
    elif kind == "处置":
        basis = ctx.results[data["依据"]]
        require(basis["values"]["区域"] == data["区域"] and basis["values"]["结论"] == "超标",
                "依据", "须引用本区域的超标研判")
        spent = sum(row["费用"] for zone, (_, row) in current(ctx, "处置").items() if zone != data["区域"])
        require(spent + data["费用"] <= ctx.inputs["预算"], "费用", f"剩余预算 {ctx.inputs['预算'] - spent}")
    elif kind == "复测":
        sample = readings(ctx, data)
        judged = current(ctx, "研判").get(data["区域"])
        require(judged, "区域", "该区域尚无有效研判")
        require(data["中位值"] <= data["限值"], "中位值", "浓度仍超标，继续处置")
        if judged[1]["结论"] == "超标":
            done = current(ctx, "处置").get(data["区域"])
            require(done and order(sample) > order(done[0]), "检测", "须使用处置之后采集的样本")
    elif kind == "结案":
        require(set(data["复测"]) == {ref for ref, _ in current(ctx, "复测").values()}, "复测", "须引用全部有效复测")
        treated = current(ctx, "处置")
        require(data["处置区域数"] == len(treated), "处置区域数", f"应为 {len(treated)}")
        total = sum(row["费用"] for _, row in treated.values())
        require(data["总费用"] == total, "总费用", f"应为 {total}")


def check_completion(ctx):
    limit = ctx.business.get("处置标准")
    gaps = []
    for kind in ("研判", "复测"):
        gaps += [f"{zone}的{kind}沿用旧标准，须重做" for zone, (_, row) in current(ctx, kind).items() if row["限值"] != limit]
    treated = current(ctx, "处置")
    gaps += [f"{zone}超标但尚无有效处置" for zone, (_, row) in current(ctx, "研判").items()
             if row["结论"] == "超标" and zone not in treated]
    return gaps
