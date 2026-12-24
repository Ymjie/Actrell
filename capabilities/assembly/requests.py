"""The standard Trellis capability set."""

from ...kernel.capabilities import Registry
from ..delegation.plugin import DELEGATION
from ..delivery import DELIVERY
from ..evidence.plugin import EVIDENCE
from ..native_sync import NATIVE_SYNC
from ..provenance.plugin import PROVENANCE
from .manifest import validate_uses

REGISTRY = Registry(DELEGATION, PROVENANCE, EVIDENCE, DELIVERY, NATIVE_SYNC, namespace="coord")
ACTIONS = REGISTRY.actions
contract = REGISTRY.contract


def declared_uses(config, name):
    return validate_uses(config, name, REGISTRY)
