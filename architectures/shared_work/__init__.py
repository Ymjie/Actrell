"""主会话参与实施，按需分工，可用工作板。"""

from pathlib import Path

from .review import assess as assess
from .workflow import commands as commands
from .workflow import context as context
from .workflow import initial_state as initial_state
from .workflow import permissions as permissions

root = Path(__file__).parent
name = "shared-work"
title = "共享实施架构"
summary = "主会话参与实施，按需分工，可用工作板。"
version = "4.0"
cost = "按参与成员和同步次数增长"
limits = (
    "工作板随本架构开放。仅本阶段需要 workspace 时将其列为阶段要求。"
    "成员实施对应 delegation，独立复核对应 independent-review，原件先行对应 original-first。"
)
features = ["workspace", "delegation", "independent-review", "original-first"]
required_features = []
use_child_outputs = True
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
