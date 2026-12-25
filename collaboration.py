"""Optional views over an architecture's own JSON state. Only the host runs workers."""

from dataclasses import dataclass
from typing import Callable, Literal, Protocol

from . import ExecutionOptions, Instance

__all__ = [
    "Participants", "Workspace", "Communication", "Execution",
    "CommunicationViolation", "Host", "Receipt", "run_round",
]


@dataclass(frozen=True)
class Participants:
    roles: dict[str, str]

    def __post_init__(self):
        for member, role in self.roles.items():
            if not member or member != member.strip() or not role.strip():
                raise ValueError("expected a participant name and role")

    def pending(self, receipts):
        return [member for member in self.roles if member not in receipts]


@dataclass(frozen=True)
class Workspace:
    shared: list
    private: dict[str, list]

    def inputs(self, participant: str, published: list, *, include_private=True):
        """Project one assignment. The architecture chooses what to publish to this recipient."""
        inputs = {"shared": self.shared, "published": published}
        if include_private:
            inputs["private"] = self.private.get(participant, [])
        return inputs


@dataclass(frozen=True)
class Communication:
    mode: Literal["open", "managed", "isolated"]
    required: tuple[str, ...] = ()
    preferred: tuple[str, ...] = ()

    def __post_init__(self):
        if self.mode not in ("open", "managed", "isolated"):
            raise ValueError("unknown communication mode")

    def requirements(self):
        baseline = () if self.mode == "open" else ("independent_context", self.mode)
        required = list(dict.fromkeys((*baseline, *self.required)))
        return {"communication": self.mode, "required": required, "preferred": list(self.preferred)}

    def missing(self, capabilities):
        return sorted(set(self.requirements()["required"]) - set(capabilities))


@dataclass(frozen=True)
class Execution:
    """Bind one round to its receipts in the current state draft."""

    number: int
    participants: Participants
    communication: Communication
    receipts: dict

    def pending(self):
        return self.participants.pending(self.receipts)

    def plan(self, capabilities: list[str], assignment: Callable[[str], dict]):
        missing = self.communication.missing(capabilities)
        assignments = []
        if not missing:
            for member in self.pending():
                assignments.append({**assignment(member), "participant": member,
                                    "role": self.participants.roles[member]})
        return {"round": self.number, "requirements": self.communication.requirements(),
                "missing": missing, "assignments": assignments}

    def submit(self, number, participant, session, capabilities, result, *, prior_sessions=()):
        if number != self.number:
            raise ValueError("stale round")
        if participant not in self.pending():
            raise ValueError("unknown participant or duplicate submission")
        missing = self.communication.missing(capabilities)
        if missing:
            raise ValueError(f"missing capabilities: {missing}")
        session = session.strip()
        if not session:
            raise ValueError("expected a session")
        if session in prior_sessions or any(item["session"] == session for item in self.receipts.values()):
            raise ValueError("session already used")
        self.receipts[participant] = {"session": session, "capabilities": capabilities, "result": result}
        return {"round": self.number, "pending": self.pending()}


class CommunicationViolation(Exception):
    """The host observed a breach of the current controlled round."""


@dataclass(frozen=True)
class Receipt:
    session: str
    capabilities: list[str]
    result: dict


class Host(Protocol):
    capabilities: list[str]

    def run(self, *, key: tuple[str, int, str], requirements: dict, assignment: dict) -> Receipt:
        """Give only assignment to a worker. Keep the key and execution metadata on the host."""
        ...


def run_round(instance: Instance, host: Host):
    """Run pending assignments once, committing each receipt before dispatching the next."""
    response = instance.execute("round_plan", {"capabilities": host.capabilities})
    plan = response["result"]
    number = plan["round"]
    if plan["missing"]:
        return {"round": number, "status": "waiting", "missing": plan["missing"]}

    for assignment in plan["assignments"]:
        participant = assignment["participant"]
        try:
            receipt = host.run(key=(instance.id, number, participant),
                               requirements=plan["requirements"], assignment=assignment)
        except CommunicationViolation as error:
            reason = str(error).strip() or "communication violation"
            # A late report must also invalidate any publications based on this round.
            restart = instance.execute("report_violation", {"round": number, "reason": reason})
            return {**restart["result"], "violation": reason}
        response = instance.execute("submit", {
            "round": number, "participant": participant, "session": receipt.session,
            "capabilities": receipt.capabilities, "result": receipt.result,
        }, options=ExecutionOptions(expected_revision=response["revision"]))

    options = ExecutionOptions(expected_revision=response["revision"])
    return instance.execute("publish", {"round": number}, options=options)["result"]
