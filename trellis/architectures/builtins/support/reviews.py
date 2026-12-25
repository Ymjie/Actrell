"""Review policy shared by work architectures. Each subject is one exact submission or evidence ID."""

from typing import Literal

from ....atoms import revisions
from .values import text

Verdict = Literal["pass", "fail", "uncertain"]


def record(state, subject, reviewer, verdict, basis, contributors):
    reviewer = text(reviewer) if reviewer is not None else None
    if state["independent_review"]:
        if reviewer is None or None in contributors:
            raise ValueError("independent review needs named contributors and a named reviewer")
        if reviewer in contributors:
            raise ValueError("reviewer contributed to the result or its sources")
    review = {"reviewer": reviewer, "verdict": verdict, "basis": text(basis)}
    revisions.add(state["reviews"], subject, review)
    return review


def latest(state, subject):
    row = revisions.current(state["reviews"], subject)
    return row["value"] if row else None


def needed(state, subject):
    current = latest(state, subject)
    return current["verdict"] != "pass" if current else state["independent_review"]
