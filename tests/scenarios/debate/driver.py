"""Reveal individual opinions only after all three submissions."""

from trellis.capabilities.architectures import Decision, Driver


def participants(view):
    return [key for key, item in view.ext("delegation").assignments.items() if item.stage_id == view.stage_id]


def available(view):
    state = view.state
    if state["conclusion"]:
        return None
    if view.identity == "main":
        if len(state["votes"]) == 3:
            return "coord:next"
        if not state["revealed"] and len(state["opinions"]) == 3:
            return "coord:reveal"
    elif state["revealed"]:
        if view.actor_id not in state["votes"]:
            return "coord:vote"
    elif view.actor_id not in state["opinions"]:
        return "coord:submit"
    return None


def new_round(history):
    return {"round": len(history) + 1, "history": history, "opinions": {}, "revealed": False,
            "votes": {}, "conclusion": None}


class Implementation(Driver):
    def guidance(self, view):
        actions = [name for name in view.permissions if not name.startswith("coord:")]
        actions.append("coord:inspect")
        if action := available(view):
            actions.append(action)
        if len(participants(view)) == 3 and "delegate" in actions:
            actions.remove("delegate")
        return {"actions": actions, "steps": [f"Round {view.state['round']}"]}

    def decide(self, view, request):
        action, params, state = request.action, request.params, view.state
        if action == "delegate" and len(participants(view)) == 3:
            return Decision(denial="three seats already assigned")
        if action == "handoff" and not state["conclusion"]:
            return Decision(denial="finish the vote first")
        if action == "coord:inspect":
            result = dict(state)
            for field, visible in (("opinions", state["revealed"]), ("votes", len(state["votes"]) == 3)):
                if not visible:
                    result[field] = {k: v for k, v in state[field].items() if k == view.actor_id}
            return Decision(result)
        if not action.startswith("coord:"):
            return Decision()
        if params["round"] != state["round"] or action != available(view):
            return Decision(denial="action unavailable in this round")
        if action == "coord:submit" and not params["opinion"].strip():
            return Decision(denial="supply an opinion")
        if action == "coord:vote" and (params["choice"] not in ("A", "B") or not params["reason"].strip()):
            return Decision(denial="vote A or B with a reason")
        return Decision(params)

    def observe(self, view, changes):
        state = dict(view.state)
        for change in changes:
            if change.event == "activated":
                state = new_round([])
            if change.event != "coord":
                continue
            action, data = change.details["action"], change.details["result"]
            if action == "coord:submit":
                state["opinions"] = {**state["opinions"], view.actor_id: data["opinion"]}
            elif action == "coord:reveal":
                state["revealed"] = True
            elif action == "coord:vote":
                state["votes"] = {**state["votes"], view.actor_id: data}
                if len(state["votes"]) == 3 and len({v["choice"] for v in state["votes"].values()}) == 1:
                    state["conclusion"] = data["choice"]
            elif action == "coord:next":
                record = {key: state[key] for key in ("round", "opinions", "votes")}
                state = new_round([*state["history"], record])
        return state

    def acceptance(self, view, selection):
        if not view.state["conclusion"]:
            return {"gaps": ["need a unanimous vote"]}
        return {"receipts": participants(view)}
