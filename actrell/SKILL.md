---
name: actrell
description: 在需要跨会话接续、等待补充、反复修订、条件交付、协作留痕或复用方法时，按需生成和运行架构。也用于用户点名 Actrell、架构或实例的请求。
---

# 选择入口

沿用宿主的推理、工具与协作方式。能直接完成且无需留档时直接处理。按需引入架构，复用方法或保存值得接续的进展。

自行定位实例，以用户的语言回答结果、依据和待补事项。多项相似时按主题或用户熟悉的标识确认。仅按需说明技术细节。

已接通并绑定当前项目时用 [MCP](skills/actrell-mcp/SKILL.md) 的 actrell_read、actrell_start、actrell_act。否则在业务目录用本文件旁的 run，形式为 `RUN read --json '{}'`。[CLI 接入](skills/actrell-cli/SKILL.md) · [请求表](skills/actrell-protocol/SKILL.md)

- 续办用 read {} 找实例，再 read {"instance_id":"实例号"} 核对材料和进度。
- 点名新办用 read {"name":"架构名","ref":"architecture"} 取表单，再 start {"name":"架构名","inputs":{}} 填本次实参。
- 方法待定用 read {"ref":"architectures"} 查可复用架构。需要生成时查[设计入口](skills/actrell-design/SKILL.md)或 read {"ref":"authoring"}。只设计时按名核对文件即可。

actions 只列当前可提交的变化。随时可以继续探索、调用工具、质疑假设或改换思路。提交时依据事实和 criteria 选择完整操作名，act 传 view_id、action，有手填项时按 fields 传 values。遇到 same_fields 沿用上次同名表单。按需用 read 加 view_id 和 ref 或 help_ref 查详情。拒绝先看原因和 hint。[协作与交接](skills/actrell-multi-agent/SKILL.md)

提交关键结论前，回到原始依据核对。涉及计算时，优先用宿主已有工具独立复算。回读用于确认实际保存的内容。

finish 永久封存。还有必答项或等待补件时，先用 record 或业务操作保存进展，供后续会话接手。
