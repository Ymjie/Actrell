"""主会话组织和验收，成员实施。"""

from pathlib import Path

from ...kernel import collect
from . import api, collaboration, review
from .collaboration import context
from .lib.coordination import authorize, describe_action, entry, member_snapshot, participants
from .lib.work import attach, initial_state, inputs, prepare_workspace, validate, verify
from .review import assess

__all__ = [
    "name", "title", "summary", "version", "cost", "limits", "features", "required_features", "roles",
    "host_requirements", "inputs", "initial_state", "validate", "context", "commands",
    "attach", "verify", "prepare_workspace", "assess",
    "authorize", "describe_action", "entry", "member_snapshot", "participants",
]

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


def host_requirements(features):
    return {"delegation"}
