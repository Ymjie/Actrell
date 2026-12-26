from itertools import islice

PAGE = 20
INTENTS = {
    "work": "按目标创建工作，submission 填新增字段规格",
    "role": "增设或修订角色，更新时带 version",
    "work_type": "登记或调整可复用的工作标准",
    "business": "写入正式业务分区，value 为完整新值",
    "decision": "记录或修订决定及其依据",
    "resource": "调整全局或指定工作类型的并行上限",
    "obligation": "登记必做事项、改派、判断或有据撤销",
    "cancel": "处置未领取工作，已领取用 submit --control cancel",
    "delivery": "选择当前已采纳成果并提供收尾依据",
}


def compact(value, depth=0):
    if isinstance(value, str) and len(value) > 240:
        return value[:240] + "…"
    if isinstance(value, (list, dict)):
        if depth == 3:
            return {"count": len(value)}
        limit = PAGE if depth == 0 else 5
        if isinstance(value, dict):
            return {k: compact(v, depth + 1) for k, v in islice(value.items(), limit)}
        return [compact(v, depth + 1) for v in value[:limit]]
    return value


GAPS = {
    "gap.result": "缺少成果 {kind}", "gap.coverage": "尚未覆盖 {value}", "gap.active": "尚有工作未结束",
    "gap.business": "缺少 {ref}", "gap.final": "缺少最终交付 {kind}", "gap.delivery": "请选择成果并提出 delivery",
    "gap.stale": "交付成果已失效", "gap.obligation": "{ref} · {status}", "gap.business_rule": "{message}",
    "gap.type": "类型 {kind} 当前不可用", "gap.role": "角色 {role} 当前不可用", "gap.exclusive": "独占工作执行中",
}


def summary(data):
    data["gaps"] = [GAPS[g["code"]].format(ref=g.get("ref"), **g["parameters"]) for g in data["gaps"]]
    for key in ("inputs", "rules", "roles", "completion", "resources", "business", "formal_decisions"):
        data[key] = compact(data[key])
    proposals = data.pop("intents")
    actions = data["actions"]
    operations = {"contracts/propose/" + key: INTENTS[key] for key in proposals}
    for command in ("claim", "submit"):
        if command in actions:
            operations["contracts/" + command] = "领取" if command == "claim" else "提交及工作控制"
    return {**data, "operations": operations}
