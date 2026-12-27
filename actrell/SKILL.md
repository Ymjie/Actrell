---
name: actrell
description: 按任务生成、保存、复用和运行工作架构。跨会话接续、等待补件、反复修订、条件交付、署名认领或多人协作时主动考虑。用户点名 Actrell、已有架构或实例时使用。
---

# 选择工作方法

纯 JSON 和带 Python 扩展的架构都由宿主推进。宿主负责调查、判断、派工和交付。先确认目标、已有进度和交付条件。一次可完成且无需跟踪的任务通常直接做。

## 选择入口

本文件所在目录是包目录，入口 run、手册 references/、专项说明 skills/ 都在这里。相对链接从链接所在文件解析。

读取[共用协议](skills/actrell-protocol/SKILL.md)和一种接入说明。已绑定当前项目用 [MCP](skills/actrell-mcp/SKILL.md)，否则用 [CLI](skills/actrell-cli/SKILL.md)。切换前核对项目、身份及上次写入。

**新建、修订或编译任何架构前，先通读[架构设计](skills/actrell-design/SKILL.md)。** 工具入口用 `read {"ref":"authoring"}` 取得同一份说明。逐项检查目标与配置、字段、记录、模型判断、流程、协作、交付、程序扩展、验证和演化，按委托选用。

## 决策顺序

| 委托 | 入口 | 达成条件 |
| --- | --- | --- |
| 续办、补充或纠正 | read 找原实例，核对实参和最近进度 | 沿原快照继续，已封存则核对交付 |
| 只建或修订架构 | 写项目架构文件，用 read 检查 | 交付文件、名称、版本和必要诊断，零实例 |
| 新办且点名方法 | 按名称 read 查该架构表单 | 核对来源和实参，创建独立实例 |
| 新办且方法待定 | read 检索架构 | 复用或写好文件，再按名称 start |

架构是一类工作的抽象方法，实例是一件具体委托。用宿主文件工具在业务项目的 `.actrell/v9.3/architectures/<名称>.json` 编写声明。启动只传名称、本次实参和需要的选项。只设计时交付可编辑文件。改进方法时先[看历史证据](skills/actrell-design/SKILL.md#使用事实与演化)。

点名时先用 read 的 name 和 ref=architecture 查表单。`user/名称` 是个人库的完整名称，查询时原样传入。重名或多个实例相似时先核对摘要与详情，仍有歧义再确认。点名的方法缺失时说明情况。

确定方案后，按需查[声明模板](skills/actrell-protocol/SKILL.md#当场生成)、[程序开发](skills/actrell-develop/SKILL.md)和[编译与试跑](skills/actrell-compile/SKILL.md)。

执行时根据 goal、rules 和实际材料从当前回执选择下一步。操作带 purpose 时，结合 context 和 guidance 作判断，按 fields 提交结果。[多人协作与交接](skills/actrell-multi-agent/SKILL.md)后核实各分支。

**finish 会永久结束办理，封存后实例只读。** 菜单提供 finish 时，宿主仍须判断整件委托是否达标。等待补件、必答项缺证或只交阶段成果时，用 record 或架构的进展操作保存依据和待办，保留在办实例并向用户报告缺口。
