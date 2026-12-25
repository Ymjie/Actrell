from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Selection:
    phase: str
    deliver: tuple[str, ...] = ()
    delivery_ids: tuple[str, ...] = ()
