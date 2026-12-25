"""Direct entry credentials, reported capacity and session observations."""

from dataclasses import dataclass, field

from .errors import InvalidRequest, PermissionDenied


@dataclass(frozen=True, slots=True)
class Actor:
    host: object = None
    assignment_id: str | None = None
    member_key: str | None = field(default=None, repr=False)
    remaining_slots: int | None = None
    remaining_depth: int | None = None

    def __post_init__(self):
        if self.host is None:
            if (not isinstance(self.member_key, str) or not self.member_key or
                    not isinstance(self.assignment_id, str) or self.assignment_id in ("", "main")):
                raise PermissionDenied("a member needs the assignment and its entry key")
        elif self.assignment_id is not None or self.member_key is not None:
            raise PermissionDenied("choose one actor identity")
        for key, value in self.capacity.items():
            if type(value) is not int or value < 0:
                raise InvalidRequest("expected a nonnegative integer", field=key)

    @property
    def capacity(self):
        limits = {"remaining_depth": self.remaining_depth, "remaining_slots": self.remaining_slots}
        return {key: value for key, value in limits.items() if value is not None}


def check_actor(work, assignments):
    observed = work.observation
    session = observed.get("session_id")
    thread = observed.get("thread_id")
    work.hint = None
    for key, record in assignments.items():
        if (
            record["status"] == "bound"
            and thread
            and record.get("thread_id") == thread
            and key != work.store.actor
        ):
            work.hint = f"thread reported for assignment {key}"
    if not observed.get("verified"):
        return
    if not session:
        raise PermissionDenied("verified host identity needs a session_id")
    if work.actor.primary:
        for key, record in assignments.items():
            if session == record.get("session_id"):
                raise PermissionDenied(f"bound host session belongs to assignment {key}")
        saved = work.data["main_history"][-1]
        if (
            saved.get("verified")
            and saved.get("session_id") != session
            and not (work.store.resuming and observed.get("takeover"))
        ):
            raise PermissionDenied("host must attest the new main session for resume")


def remaining_capacity(work, field):
    reported = [value for value in (work.observation.get(field), work.store.capacity.get(field)) if value is not None]
    if any(type(value) is not int or value < 0 for value in reported):
        raise ValueError(f"{field} must be a nonnegative count")
    return min(reported, default=None)


@dataclass(frozen=True, slots=True)
class Principal:
    id: str
    identity: str
    primary: bool


class MemberEnvironment:
    """A host capability view for a participant session."""

    def __init__(self, project, data, allowed):
        self.project = project
        self.name = data["host"]
        self.recovery_actions = data["recovery_actions"]
        self.supported = set(data["host_features"])
        self.allowed = self.supported.intersection(allowed)

    def require(self, *features):
        missing = set(features) - self.allowed
        if missing:
            raise ValueError(f"member host features unavailable: {sorted(missing)}")

    def identity(self):
        return {}
