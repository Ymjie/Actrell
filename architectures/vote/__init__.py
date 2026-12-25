"""Default voting rules."""

from ... import collect
from ...atoms import voting

name = "vote"
version = "1.0"
description = voting.description
instructions = voting.instructions
initial_state = voting.initial_state
context = voting.context
validate = voting.validate
actions = collect(voting)
