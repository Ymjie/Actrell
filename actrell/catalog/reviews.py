"""Evidence for a host's semantic assessment, outside the executable definition."""

from .schema import STRINGS, TEXT
from ..kernel.contracts import contract, parse
from ..kernel.errors import InvalidRequest
from ..kernel.values import plain

REPORT = contract({
    "mode": {"enum": ["self", "blind"], "default": "self"},
    "reconstruction": TEXT,
    "checks": {"type": "array", "minItems": 1, "items": {"type": "object", "fields": {
        "source": TEXT, "implementation": TEXT, "scenario": TEXT, "result": TEXT,
    }}},
    "differences": {"type": "array", "items": TEXT},
    "corrections": STRINGS,
    "trials": {**STRINGS, "uniqueItems": True},
})


def behavior(definition):
    return {k: v for k, v in definition.items() if k not in ("basis", "gaps")}


def checked_report(source, artifact, data):
    report = parse(REPORT, data)
    if not report["reconstruction"].strip():
        raise InvalidRequest("需要反推描述", field="reconstruction")
    for index, check in enumerate(report["checks"]):
        if not all(value.strip() for value in check.values()):
            raise InvalidRequest("核对项须有实质内容", field=f"checks[{index}]")
        if check["source"] not in source.bundle["original"]:
            raise InvalidRequest("请引用原文连续片段", field=f"checks[{index}].source")
    if not report["differences"]:
        excerpts = [row["source"] for row in report["checks"]]
        missing = [quote for quote in artifact["definition"]["basis"] if not any(quote in s for s in excerpts)]
        if missing:
            raise InvalidRequest("核对项缺少编译依据", field="checks", missing=missing)
        if (source.bundle["files"] or "flow" in artifact["definition"]) and not report["trials"]:
            raise InvalidRequest("含程序或流程的版本需要同一候选的试跑实例号", field="trials")
    return report


def verify_review(source, artifact, review):
    if not isinstance(review, dict) or review.get("architecture_version") != source.version or (
            review.get("definition_id") != artifact["definition_id"]):
        raise InvalidRequest("核对记录与候选版本不一致", code="definition.review_invalid")
    report = checked_report(source, artifact, review.get("report"))
    evidence = review.get("evidence")
    if (not isinstance(evidence, list) or len(evidence) != len(report["trials"]) or
            any(not isinstance(row, dict) or row.get("trial_id") != key or
                row.get("definition_id") != artifact["definition_id"] or
                type(row.get("revision")) is not int or row["revision"] < 1
                for key, row in zip(report["trials"], evidence, strict=True))):
        raise InvalidRequest("试跑依据与候选不一致", code="definition.review_invalid")
    return {**plain(review), "report": report}


def approved(review):
    return bool(review) and not review["report"]["differences"]
