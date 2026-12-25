"""Board items and the event stream of one shared work item."""


def append_event(work, action, **params):
    events = work.state["board"]["events"]
    event = {"cursor": len(events) + 1, "actor": work.actor.id, "action": action, **params}
    events.append(event)
    return event


def record(work, action, **params):
    return work.record(action, append_event(work, action, **params))


def new_item(work, kind, text):
    key = f"item-{work.base_revision + 1}"
    work.state["board"]["items"][key] = {
        "id": key, "kind": kind, "text": text, "owner": None, "state": "open",
    }
    return record(work, kind, item=key, text=text)


def unfinished(work, key):
    item = work.state["board"]["items"].get(key)
    if not item or item["state"] == "done":
        raise ValueError("unknown or closed item")
    return item


def claimed(work, key):
    item = unfinished(work, key)
    if item["state"] != "claimed" or work.actor.id not in (item["owner"], "main"):
        raise ValueError("work belongs to another member")
    return item


def release_claims(work, owner=None):
    for key, item in work.state["board"]["items"].items():
        if item["state"] == "claimed" and (owner is None or item["owner"] == owner):
            item.update(state="open", owner=None)
            append_event(work, "released", item=key)
