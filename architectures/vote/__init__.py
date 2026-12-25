"""Default voting rules, also usable as an entire component."""

from ...atoms import voting as ballot
from ...atoms.voting import (
    authoring, can_close, cast, close, context, description, initial_state, instructions,
    sample_vote, tally, validate, voting,
)

name = "vote"
version = ballot.version
used_atoms = (ballot,)
actions = (cast, tally, close)
