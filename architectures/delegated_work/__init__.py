"""主会话组织和验收，成员实施。"""

from pathlib import Path

from ...kernel import collect
from . import api
from .lib.work import attach, initialize, inputs, prepare_workspace, validate, verify
from . import collaboration, review
from .collaboration import context, initial_state
from .lib.coordination import authorize, describe_action, entry, member_snapshot, participants
from .review import assess

commands = collect(api, collaboration, review)

root = Path(__file__).parent
name = "delegated-work"
title = "委派实施架构"
summary = "主会话组织和验收，成员实施。"
version = "3.0"
cost = "至少一个执行会话，可另设独立复核者"
limits = "需要宿主支持且项目允许委派。交付物必须归属本工作项已采纳的实施成员。独立复核对应 independent-review，原件先行对应 original-first。"
features = ["delegation", "independent-review", "original-first"]
required_features = ["delegation"]
roles = {"member": "roles/member.md", "reviewer": "roles/reviewer.md"}
identities = {}
use_child_outputs = True


def host_requirements(features):
    return {"delegation"}
