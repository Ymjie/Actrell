"""Evidence for a host's semantic assessment, outside the executable definition."""

from .schema import STRINGS, TEXT
from ..kernel.contracts import contract, parse
from ..kernel.errors import InvalidRequest
from ..kernel.values import plain
from ..kernel.payload import check_payload

USABILITY = {
    "completeness": "仅靠公开业务能力能完成哪些原文任务？",
    "encapsulation": "有无必须手工维护内部结构的步骤？",
    "states": "未提供、待核实、否定、失效和已核实能否区分？",
    "freedom": "哪些合法替代路径和改道经过试跑？",
    "independence": "业务逻辑能否独立于宿主命令和呈现方式成立？",
}
METRICS = ("calls", "mistakes", "rejections", "receipt_chars", "extra_reads")
COUNT = {"type": "integer", "minimum": 0}
REPORT = contract({
    "usability": {"type": "object", "required": False, "fields": {
        **{name: TEXT for name in USABILITY},
        "cost": {"type": "object", "fields": {**{name: COUNT for name in METRICS},
                                              "uncached_input": {**COUNT, "required": False}}},
    }},
    "mode": {"enum": ["self", "blind"], "default": "self"},
    "reconstruction": TEXT,
    "checks": {"type": "array", "minItems": 1, "items": {"type": "object", "fields": {
        "source": TEXT, "implementation": TEXT, "scenario": TEXT, "result": TEXT,
    }}},
    "differences": {"type": "array", "items": TEXT},
    "corrections": STRINGS,
    "trials": {**STRINGS, "uniqueItems": True},
})


CHECKLIST = contract({"basis": STRINGS, "gaps": STRINGS})


def checked_checklist(source, data):
    check_payload(data, "checklist", definition=True)
    result = parse(CHECKLIST, data)
    for index, quote in enumerate(result["basis"]):
        if not quote.strip() or quote not in source.bundle["original"]:
            raise InvalidRequest("unknown source excerpt", field=f"checklist.basis[{index}]", code="definition.basis")
    return result


def checked_report(source, artifact, checklist, data):
    report = parse(REPORT, data)
    usability = report.get("usability")
    if usability:
        if any(not usability[key].strip() for key in USABILITY):
            raise InvalidRequest("需要业务核对结果", field="usability")
        cost = usability["cost"]
        if cost["rejections"] > cost["calls"] or (report["trials"] and not cost["calls"]):
            raise InvalidRequest("请核对调用与拒绝次数", field="usability.cost")
    if not report["reconstruction"].strip():
        raise InvalidRequest("需要反推描述", field="reconstruction")
    for index, check in enumerate(report["checks"]):
        if not all(value.strip() for value in check.values()):
            raise InvalidRequest("核对项须有实质内容", field=f"checks[{index}]")
        if check["source"] not in source.bundle["original"]:
            raise InvalidRequest("请引用原文连续片段", field=f"checks[{index}].source")
    if not report["differences"]:
        if checklist["gaps"]:
            raise InvalidRequest("仍有未落实的要求", code="definition.gaps", gaps=checklist["gaps"])
        excerpts = [row["source"] for row in report["checks"]]
        missing = [quote for quote in checklist["basis"] if not any(quote in s for s in excerpts)]
        if missing:
            raise InvalidRequest("核对项缺少编译依据", field="checks", missing=missing)
        if source.bundle["files"] or "flow" in artifact["definition"]:
            if not report["trials"]:
                raise InvalidRequest("含程序或流程的版本需要同一候选的试跑实例号", field="trials")
            if not usability:
                raise InvalidRequest("请补充业务核对和试跑成本", field="usability", expected=REPORT["usability"])
    return report


def verify_review(source, artifact, review):
    if not isinstance(review, dict) or review.get("architecture_version") != source.version or (
            review.get("definition_id") != artifact["definition_id"]):
        raise InvalidRequest("核对记录与候选版本不一致", code="definition.review_invalid")
    if not isinstance(review.get("checklist"), dict) or not isinstance(review.get("time"), str):
        raise InvalidRequest("审核底稿缺失", code="definition.review_invalid")
    checklist = checked_checklist(source, review["checklist"])
    if "report" not in review:
        if set(review) != {"time", "checklist", "architecture_version", "definition_id"}:
            raise InvalidRequest("审核记录不完整", code="definition.review_invalid")
        return {**review, "checklist": checklist}
    report = checked_report(source, artifact, checklist, review["report"])
    evidence = review.get("evidence")
    if (not isinstance(evidence, list) or len(evidence) != len(report["trials"]) or
            any(not isinstance(row, dict) or row.get("trial_id") != key or
                row.get("definition_id") != artifact["definition_id"] or row.get("architecture_version") != source.version or
                type(row.get("maintenance_writes")) is not int or row["maintenance_writes"] < 0 or
                not isinstance(row.get("performed"), list) or type(row.get("completed")) is not bool or
                type(row.get("rejections")) is not int or row["rejections"] < 0 or
                type(row.get("revision")) is not int or row["revision"] < 1
                for key, row in zip(report["trials"], evidence, strict=True))):
        raise InvalidRequest("试跑依据与候选不一致", code="definition.review_invalid")
    if evidence and not report["differences"] and all(row["maintenance_writes"] for row in evidence):
        raise InvalidRequest("需要仅使用公开业务能力的试跑", field="trials")
    return {**plain(review), "report": report}


def approved(review):
    return bool(review and review.get("report")) and not review["report"]["differences"]
