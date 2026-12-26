"""Host-planned research with rolling admission and traceable evidence."""

from .support.values import distinct, text

name = "research-brief"
version = "1.0"
description = "围绕主题自主调研，按需覆盖必答问题，引用可追溯证据交付简报。"
instructions = (
    "主控自主决定调研方向。提出 research 工作时可用 inputs.question 选择必答题编号，"
    "通过 materials 引用已有成果，按需扩展提交字段或要求复核。只登记真实来源。"
    "核对覆盖范围后单独提出 brief 工作，交付简报并说明收尾依据。"
)
authoring = "按 workers 补位。receive 保存已通过的调研和证据引用。completion 只采纳已核对覆盖的简报。"
input_fields = {
    "topic": {"description": "调研主题", "minLength": 1},
    "workers": {"minimum": 1, "description": "同时在做的调研工作上限"},
    "questions": {"description": "可选的必答问题清单，省略时由主控决定覆盖范围"},
}
TEXT = {"type": "string", "minLength": 1}


def initial_state(topic: str, workers: int = 5, questions: list[str] | None = None):
    required = {f"Q{i}": q for i, q in enumerate(distinct(questions), 1)}
    return {"topic": text(topic), "workers": workers, "questions": required,
            "findings": {}, "answers": {}, "brief": None}


def missing(state):
    return [key for key in state["questions"] if key not in state["answers"]]


def context(state):
    return {"topic": state["topic"], "workers": state["workers"], "questions": state["questions"],
            "unanswered": missing(state), "answers": state["answers"], "findings": list(state["findings"]),
            "brief": state["brief"]}


def proposals(state):
    if state["brief"]:
        return {}
    inputs = {}
    if state["questions"]:
        inputs["question"] = {"enum": list(state["questions"]), "required": False}
    evidence = {"type": "object", "fields": {"source": TEXT, "content": TEXT}}
    choices = {"research": {
        "description": "自主调研、补充调查或交叉核实", "inputs": inputs,
        "requirements": ["区分事实和推测，结论附原始来源"],
        "submission": {"conclusion": TEXT, "evidence": {"type": "array", "minItems": 1, "items": evidence}},
    }}
    if state["findings"] and not missing(state):
        choices["brief"] = {
            "description": "主控交付最终简报，引用覆盖所有必答问题的调研成果", "exclusive": True,
            "submission": {"report": TEXT, "basis": {**TEXT, "description": "说明覆盖范围以及为何可以收尾"},
                           "references": {"type": "array", "minItems": 1,
                                          "items": {"type": "reference", "enum": list(state["findings"])}}},
        }
    return choices


def advance(state, flow):
    occupied = sum(work["status"] != "queued" for work in flow.active if work["kind"])
    for work in flow.queued[:max(0, state["workers"] - occupied)]:
        details = {"topic": state["topic"]}
        question = work["inputs"].get("question")
        if question:
            details["question"] = state["questions"][question]
        if work["kind"] == "brief":
            details.update(context(state))
        flow.start(work, details=details)


def receive(state, work, result):
    values = result["values"]
    ref = result["result_id"]
    if work["kind"] == "research":
        for row in values["evidence"]:
            text(row["source"])
            text(row["content"])
        question = work["inputs"].get("question")
        state["findings"][ref] = {"question": question, "conclusion": text(values["conclusion"])}
        if question:
            state["answers"].setdefault(question, []).append(ref)
    else:
        refs = distinct(values["references"])
        if missing(state) or any(not set(group).intersection(refs) for group in state["answers"].values()):
            raise ValueError("references must cover every required question")
        state["brief"] = {"result_id": ref, "report": text(values["report"]),
                          "basis": text(values["basis"]), "references": refs}


def completion(state):
    return state["brief"]
