"""Resolve delivery sources against committed input and event values."""


def latest_event(doc, action):
    for revision in range(doc["revision"], 1, -1):
        event = doc["events"][str(revision)]
        if event["action"] == action and not event.get("maintenance"):
            return revision, event
    return None, {}


def resolve_sources(doc):
    resolved = {}
    gaps = []
    for name, spec in doc["definition"].get("finish", {}).items():
        if "from" not in spec:
            continue
        source = spec["from"]
        if "input" in source:
            revision, values, field = 1, doc["inputs"], source["input"]
            origin = "inputs"
        else:
            origin = source["action"]
            revision, event = latest_event(doc, origin)
            values, field = event.get("values", {}), source["field"]
        if field in values:
            resolved[name] = {"revision": revision, "value": values[field]}
        else:
            gaps.append(f"交付字段 {name} 缺少 {origin} 中的 {field}")
    return resolved, gaps
