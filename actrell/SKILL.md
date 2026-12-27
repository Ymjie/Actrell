---
name: actrell
description: 按任务生成、保存、复用和运行工作架构。跨会话接续、等待补件、反复修订、条件交付、署名认领或多人协作时主动考虑。用户点名 Actrell、已有架构或实例时使用。
---

# 选择工作方法

宿主负责调查、判断、派工和交付。架构表达可用操作和确定性约束。先确认目标、已有进度和交付条件。一次可完成且无需跟踪的任务通常直接做。

## 选择入口

本文件所在目录是包目录，入口 run、手册 references/、专项说明 skills/ 都在这里。相对链接从链接所在文件解析。

读取[共用协议](skills/actrell-protocol/SKILL.md)和一种接入说明。已绑定当前项目用 [MCP](skills/actrell-mcp/SKILL.md)，否则用 [CLI](skills/actrell-cli/SKILL.md)。切换前核对项目、身份及上次写入。

## 决策顺序

| 委托 | 入口 | 达成条件 |
| --- | --- | --- |
| 续办、补充或纠正 | read 找原实例，核对实参和最近进度 | 沿原快照继续，已封存则核对交付 |
| 只建或修订方法 | define 保存可复用的项目定义 | 取得名称、版本和表单即可结束 |
| 新办且点名方法 | start 查该架构表单 | 核对来源和实参，创建独立实例 |
| 新办且方法待定 | start 发现项目方法 | 适用则复用，否则修订或生成并启动 |

重名或多个实例相似时先核对摘要与详情，仍有歧义再确认。点名的方法缺失时说明情况。

只读当前任务需要的章节。顺序、必填、署名、原值交付用[项目声明](skills/actrell-protocol/SKILL.md#当场生成)。复杂权责用[设计](skills/actrell-design/SKILL.md)，动态计算用[程序开发](skills/actrell-develop/SKILL.md)，外部包用[编译与试跑](skills/actrell-compile/SKILL.md)。

执行时从当前回执选一步，核对实际结果再决定下一步。等待补件或阶段交付时留下依据和待办。[多人协作与交接](skills/actrell-multi-agent/SKILL.md)后核实各分支，整件委托达标再封存。
