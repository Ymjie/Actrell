"""The standard Trellis capability set."""

from ..kernel.capabilities import Registry
from .delegation.plugin import DELEGATION
from .delivery import DELIVERY
from .evidence.plugin import EVIDENCE
from .manifest import validate_uses
from .native_sync import NATIVE_SYNC
from .provenance.plugin import PROVENANCE

REGISTRY = Registry(DELEGATION, PROVENANCE, EVIDENCE, DELIVERY, NATIVE_SYNC)
PERMISSIONS = REGISTRY.permissions
ACTIONS = REGISTRY.actions
contract = REGISTRY.contract


def declared_uses(config, name):
    return validate_uses(config, name, REGISTRY)
