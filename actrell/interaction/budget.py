"""Optional details fit as complete compact JSON values, measured in Unicode characters."""

import json

FORMS = 800
CANDIDATES = 1200
BUSINESS = 1200
SUMMARY_SECTION = 1800
RESUME = 3000
REVIEW = 2500
SUBMISSION = 2500
DELIVERY = 4000


def size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def fits(value, budget):
    return size(value) <= budget


def omitted(data, key, total, shown, **lookup):
    if shown < total:
        data.setdefault("truncated", {})[key] = dict(total=total, shown=shown, remaining=total - shown, **lookup)
