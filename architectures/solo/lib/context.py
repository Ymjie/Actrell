"""Current work and acceptance criteria for the main session."""


def context(work, *, brief=False):
    model = work.model
    result = {
        "actor": {"id": "main", "identity": "main"},
        "architecture": {key: work.architecture[key] for key in ("id", "version", "chosen_by", "reason")},
        "workspace": work.state["workspace"], "outcome": work.data["outcome"],
        "constraints": work.state["constraints"], "current": dict(work.state["latest"]),
        "expected": work.state["expected"], "delivery_dir": work.state["delivery_dir"],
        "acceptance": work.criteria,
    }
    if not brief:
        result["instructions"] = (model.root / "roles/main.md").read_text(encoding="utf-8")
        result["allowed"] = sorted(work.host.allowed)
    return result
