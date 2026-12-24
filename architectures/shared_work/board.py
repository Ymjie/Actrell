"""Shared board with exclusive claims and recipient-scoped messages."""


def run(work, call):
    result = event_for(work, call.action, call.params)
    if call.action == "board":
        return work.response(stage=work.stage["id"], result=result)
    append(work.state, result)
    return work.record(call.action, result)


def event_for(work, action, params):
    board = work.state.get("board", {})
    events, items = board.get("events", ()), board.get("items", {})
    sender = work.actor.id
    if action == "board":
        start = params["since"] or 0
        if not 0 <= start <= len(events):
            raise ValueError("invalid board cursor")
        visible = [e for e in events[start:] if e.get("to") in (None, sender) or e["actor"] == sender]
        return {"cursor": len(events), "events": visible, "items": items if params["since"] is None else {}}

    event = {"cursor": len(events) + 1, "actor": sender, "action": action, **params}
    if action == "message":
        target = work.data["assignments"].get(params["to"])
        if params["to"] != "main" and (not target or target["stage"] != work.stage["id"] or target["status"] != "bound"):
            raise ValueError("unknown or inactive recipient")
    elif action in ("offer", "challenge"):
        event["item"] = f"item-{work.base_revision + 1}"
    elif "item" in params:
        item = items.get(params["item"])
        if not item or item["state"] == "done":
            raise ValueError("unknown or closed item")
        if action == "resolve":
            if sender != "main" or item["kind"] != "challenge":
                raise ValueError("main resolves challenges")
        elif action == "claim":
            if item["state"] != "open":
                raise ValueError("already claimed")
        elif item["state"] != "claimed" or sender not in (item["owner"], "main"):
            raise ValueError("work belongs to another member")
        elif action == "done" and item["kind"] == "challenge":
            raise ValueError("use resolve for challenges")
    return event


def append(state, event):
    board = state.get("board", {})
    items = dict(board.get("items", {}))
    action, key = event["action"], event.get("item")
    if action in ("offer", "challenge"):
        items[key] = {"id": key, "kind": action, "text": event["text"], "owner": None, "state": "open"}
    elif action == "claim":
        items[key] = {**items[key], "state": "claimed", "owner": event["actor"]}
    elif action in ("release", "released"):
        items[key] = {**items[key], "state": "open", "owner": None}
    elif action in ("resolve", "done"):
        items[key] = {**items[key], "state": "done", "result": event["text"]}
    state["board"] = {"items": items, "events": [*board.get("events", ()), event]}


def release_claims(work, owner=None):
    for key, item in list(work.state["board"]["items"].items()):
        if item["state"] == "claimed" and (owner is None or item["owner"] == owner):
            append(work.state, {"action": "released", "actor": "main", "item": key})
            work.save_state()
