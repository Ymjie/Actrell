"""主会话组织和验收，成员实施。"""

from pathlib import Path

from .driver import Implementation as driver

root = Path(__file__).parent
name = "delegated-work"
title = "委派实施架构"
summary = "主会话组织和验收，成员实施。"
version = "3.0"
cost = "至少一个执行会话，可另设独立复核者"
limits = "需要宿主支持且项目允许委派。交付物必须归属本阶段已采纳的实施成员。独立复核对应 independent-review，原件先行对应 original-first。"
features = ["delegation", "independent-review", "original-first"]
required_features = ["delegation"]
roles = {"member": "roles/member.md", "reviewer": "roles/reviewer.md"}
identities = {}
permissions = {"main": ["add-input",
          "evidence",
          "decide",
          "block",
          "cancel",
          "resume",
          "deliver",
          "transition",
          "finish",
          "native:get",
          "native:create",
          "native:bind",
          "native:complete",
          "delegate",
          "bind",
          "receive",
          "handoff",
          "withdraw",
          "session",
          "use-child-outputs",
          "grant-inputs",
          "coord:grant-input",
          "coord:receipts"],
 "member": ["publish"],
 "reviewer": ["coord:baseline", "coord:review"]}
actions = {"baseline": {"mode": "write", "params": {"basis": {"required": True}}},
 "grant-input": {"mode": "write",
                 "params": {"assignment": {"required": True},
                            "input": {"required": True, "repeat": True}}},
 "review": {"mode": "write",
            "params": {"ref": {"repeat": True},
                       "criterion": {},
                       "evidence-id": {},
                       "verdict": {"required": True},
                       "basis": {"required": True}}},
 "receipts": {"mode": "read", "params": {"assignment": {}, "brief": {"type": "flag"}}}}


def host_requirements(features):
    return {"delegation"}
