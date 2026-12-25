"""主会话与实施成员协作，可用工作板。"""

from pathlib import Path

from ...kernel import collect
from . import api, board, collaboration, factgraph, review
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

commands = collect(api, collaboration, review, board, factgraph)

root = Path(__file__).parent
name = "shared-work"
title = "共享实施架构"
summary = "主会话可参与实施，至少采纳一名实施成员的交接，可用工作板。"
version = "4.0"
cost = "至少一个成员会话，按参与成员和同步次数增长"
limits = (
    "工作板随本架构开放。仅本工作项需要 workspace 时将其列为工作项要求。"
    "成员实施对应 delegation，独立复核对应 independent-review，原件先行对应 original-first。"
)
features = ["workspace", "delegation", "independent-review", "original-first"]
required_features = ["delegation"]
roles = {
    "member": "roles/member.md",
    "reviewer": "roles/verifier.md",
    "investigator": "roles/investigator.md",
    "verifier": "roles/verifier.md",
    "blindspot-auditor": "roles/blindspot-auditor.md",
    "merger": "roles/merger.md",
}
identities = {
    "investigator": "member",
    "merger": "member",
    "blindspot-auditor": "reviewer",
    "verifier": "reviewer",
}


def host_requirements(features):
    return {"delegation"} if features - {"workspace"} else set()
