---
name: actrell
description: 当用户要接着上次的工作、等补件再继续、反复审改、核准后交付、复用一套做法、署名认领或多人协作时，主动保存和接续任务。也用于用户点名 Actrell、架构或实例的请求。
---

# 选择入口

根据委托判断是否启用。一次能完成且无需留档的事通常直接交付。需要接续时先查原委托，新业务才新建实例。架构保存可复用的方法。

日常回复用业务语言说明成果、依据和待补事项。自行查找并使用实例号和视图号。用户要求技术细节或需要人工排障时，再提供操作与回执。多件委托相似时，用单号、标题等业务信息确认。

已接通并绑定当前项目时用 [MCP](skills/actrell-mcp/SKILL.md) 的 actrell_read、actrell_start、actrell_act。否则在业务目录用本文件旁的 run，形式为 `RUN read --json '{}'`。[CLI 接入](skills/actrell-cli/SKILL.md) · [请求表](skills/actrell-protocol/SKILL.md)

- 续办用 read {} 找实例，再 read {"instance_id":"实例号"} 核对材料和进度。
- 点名新办用 read {"name":"架构名","ref":"architecture"} 取表单，再 start {"name":"架构名","inputs":{}} 填本次实参。
- 方法待定用 read {"ref":"architectures"} 查可复用架构。需要生成时查[设计入口](skills/actrell-design/SKILL.md)或 read {"ref":"authoring"}。只设计时按名核对文件即可。

依据当前 actions、criteria 和事实选择完整菜单键。act 传 view_id、action，有手填项时按 fields 传 values。遇到 same_fields 沿用上次同名表单。可用 read 加 view_id 和回执给出的 ref 或 help_ref 查详情。拒绝先看具体原因和 hint。[协作与交接](skills/actrell-multi-agent/SKILL.md)

finish 永久封存。还有必答项或等待补件时，先用 record 或业务操作保存进展，供后续会话接手。
