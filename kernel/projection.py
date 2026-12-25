"""Compute changes between two visible member contexts."""


def changes(previous, current, *, brief=False):
    """Compare two caller-visible projections. Only the current one authorizes work."""
    if previous is None or current.get("stop") or current.get("pending"):
        return current
    if (not isinstance(previous, dict) or previous.get("work_id") != current["work_id"]
            or previous.get("actor") != current.get("actor") or not current.get("actor")
            or current["actor"]["id"] == "main" or "changes" in previous
            or type(previous.get("revision")) is not int or previous["revision"] > current["revision"]
            or previous.get("architecture") != current.get("architecture")):
        raise ValueError("expected a previous context for this member and architecture instance")
    header = ("work_id", "actor", "revision", "status")
    result = {key: current[key] for key in header}
    result["changes"] = {
        key: value for key, value in current.items()
        if key not in header and (key not in previous or previous[key] != value)
    }
    removed = previous.keys() - current.keys()
    if brief:
        removed -= {"instructions", "allowed"}
    result["removed"] = sorted(removed)
    return result
