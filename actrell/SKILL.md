---
name: actrell
description: 生成、复用和运行工作架构。需要跨会话接续、等待补件、反复修订、条件交付、署名认领或多人协作时使用。用户点名 Actrell、架构或实例时使用。
---

# 选择入口

一次能完成且无需留档的委托通常直接交付。架构保存可复用的方法，每件具体业务新建一个实例。

已接通并绑定当前项目时用 [MCP](skills/actrell-mcp/SKILL.md) 的 actrell_read、actrell_start、actrell_act。否则在业务目录用本文件旁的 run，形式为 `RUN read --json '{}'`。[CLI 接入](skills/actrell-cli/SKILL.md) · [请求表](skills/actrell-protocol/SKILL.md)

- 续办用 read {} 找实例，再 read {"instance_id":"实例号"} 核对材料和进度。
- 点名新办用 read {"name":"架构名","ref":"architecture"} 取表单，再 start {"name":"架构名","inputs":{}} 填本次实参。
- 方法待定用 read {"ref":"architectures"} 查可复用架构。需要生成时查[设计入口](skills/actrell-design/SKILL.md)或 read {"ref":"authoring"}。只设计时按名核对文件即可。

依据当前 actions、criteria 和事实选择完整菜单键。act 传 view_id、action，有手填项时按 fields 传 values。遇到 same_fields 沿用上次同名表单。可用 read 加 view_id 和回执给出的 ref 或 help_ref 查详情。拒绝先看具体原因和 hint。[协作与交接](skills/actrell-multi-agent/SKILL.md)

finish 永久封存。还有必答项或等待补件时，先用 record 或业务操作保存进展，留实例号接续。
