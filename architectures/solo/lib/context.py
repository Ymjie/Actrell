"""Actor-scoped task information and available targets."""

from ....kernel.access import authorize


def context(work, *, brief=False):
    model = work.model
    actions, blocked, missing = [], {}, {}
    for name in work.permissions:
        try:
            authorize(work, name)
        except ValueError as exc:
            blocked[name] = str(exc)
            continue
        actions.append(name)
        spec = model.commands[name]
        required = [key for key, field in spec.fields.items() if field.required]
        if required:
            missing[name] = [*required, *spec.required_options]
    result = {
        "actor": {"id": "main", "identity": "main"},
        "architecture": {key: work.architecture[key] for key in ("id", "version", "chosen_by", "reason")},
        "workspace": work.state["workspace"], "outcome": work.data["outcome"],
        "constraints": work.state["constraints"], "current": dict(work.state["latest"]),
        "actions": actions, "blocked": blocked, "missing": missing,
        "expected": work.state["expected"], "delivery_dir": work.state["delivery_dir"],
        "acceptance": work.criteria,
    }
    if not brief:
        result["instructions"] = (model.root / "roles/main.md").read_text(encoding="utf-8")
        result["allowed"] = sorted(work.host.allowed)
    return result
