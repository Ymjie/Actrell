"""Check the workspace and find pending deliveries."""


def pending_deliveries(work):
    return [key for key, item in work.state["deliveries"].items() if item["status"] == "pending"]


def diagnostics(work):
    issues = {}
    for ref in work.artifacts.latest.values():
        if issue := work.artifacts.issue([ref]):
            issues[ref] = issue
    return {
        "pending_deliveries": pending_deliveries(work),
        "stale": list(issues),
        "version_issues": issues,
    }
