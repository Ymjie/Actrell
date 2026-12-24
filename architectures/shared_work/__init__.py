"""主会话参与实施，按需分工，可用工作板。"""

from pathlib import Path

from .driver import Implementation as driver

root = Path(__file__).parent
name = "shared-work"
title = "共享实施架构"
summary = "主会话参与实施，按需分工，可用工作板。"
version = "4.0"
cost = "按参与成员和同步次数增长"
limits = ("工作板随本架构开放。仅本阶段需要 workspace 时将其列为阶段要求。成员实施对应 delegation，独立复核对应 independent-review，原件先行对应 "
 "original-first。")
features = ["workspace", "delegation", "independent-review", "original-first"]
required_features = []
roles = {"member": "roles/member.md",
 "reviewer": "roles/verifier.md",
 "investigator": "roles/investigator.md",
 "verifier": "roles/verifier.md",
 "blindspot-auditor": "roles/blindspot-auditor.md",
 "merger": "roles/merger.md"}
identities = {"investigator": "member",
 "merger": "member",
 "blindspot-auditor": "reviewer",
 "verifier": "reviewer"}
permissions = {"main": ["add-input",
          "publish",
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
          "coord:receipts",
          "coord:board",
          "coord:facts",
          "coord:questions",
          "coord:offer",
          "coord:note",
          "coord:challenge",
          "coord:message",
          "coord:claim",
          "coord:release",
          "coord:done",
          "coord:resolve",
          "coord:add-fact",
          "coord:update-fact"],
 "member": ["publish",
            "delegate",
            "bind",
            "session",
            "withdraw",
            "receive",
            "handoff",
            "use-child-outputs",
            "coord:board",
            "coord:facts",
            "coord:questions",
            "coord:offer",
            "coord:note",
            "coord:challenge",
            "coord:message",
            "coord:claim",
            "coord:release",
            "coord:done",
            "coord:add-fact",
            "coord:update-fact"],
 "reviewer": ["coord:baseline", "coord:review"]}
actions = {"board": {"mode": "read", "params": {"since": {"type": "int"}}},
 "facts": {"mode": "read",
           "params": {"id": {},
                      "history": {"type": "flag"},
                      "tag": {"repeat": True},
                      "query": {},
                      "type": {},
                      "status": {},
                      "source-agent": {},
                      "limit": {"type": "int"}}},
 "questions": {"mode": "read"},
 "offer": {"mode": "write", "params": {"text": {"required": True}}},
 "note": {"mode": "write", "params": {"text": {"required": True}}},
 "challenge": {"mode": "write", "params": {"text": {"required": True}}},
 "message": {"mode": "write", "params": {"to": {"required": True}, "text": {"required": True}}},
 "claim": {"mode": "write", "params": {"item": {"required": True}}},
 "release": {"mode": "write", "params": {"item": {"required": True}, "text": {"required": True}}},
 "done": {"mode": "write", "params": {"item": {"required": True}, "text": {"required": True}}},
 "resolve": {"mode": "write", "params": {"item": {"required": True}, "text": {"required": True}}},
 "add-fact": {"mode": "write", "params": {"data": {"type": "json", "required": True}}},
 "update-fact": {"mode": "write", "params": {"data": {"type": "json", "required": True}}},
 "baseline": {"mode": "write", "params": {"basis": {"required": True}}},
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
    return {"delegation"} if features - {"workspace"} else set()
