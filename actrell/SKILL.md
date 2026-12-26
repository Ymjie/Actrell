---
name: actrell
description: 用户指定 Actrell、要求按架构开展工作、接续实例或编译与评估组织架构时使用。
---

# Actrell 宿主指南

优先用原生工具 `actrell_操作名`，直接传 JSON。命令行在项目根目录执行本文件同目录的 `run`（下文 RUN），JSON 可用 - 从标准输入读取。ID 是 instance_id，NAME 是架构 name。

## 选择一个入口

- **接续**：已知 ID 直接 `RUN context ID --memory M`（memory_id，按需传）。resume 就是当前冻结任务，用其 claim 继续。多份在途任务从 resume_choices 选择 W 读取。以当前状态核对记忆。缺 ID 才用 instances 或 trials 查找。
- **执行**：已知名称直接 `RUN architectures NAME`。核对 original。外部 Python 按 authorization 请求用户核对版本并明确授权。有 definition_id 时按 template 填 inputs，直接 `RUN activate NAME 输入JSON`。
- **首次执行**：同一次 architectures 已给出定义模板和能力说明。按原文填 definition，basis 逐字摘录含标点，输入规格放 definition.inputs，本次数据放 inputs。用 activate 同传 definition 和 version（CLI 附 --definition、--version），先 check 预演，成功后原参数去掉 check 正式启动。首次启动自动登记定义。compile 用于单独制作候选。

## 从当前回执直接行动

1. 结合目标、规则、gaps、blockers 自主决定分工和交付。启动已返回 context。按 forms 中的 template 填写，替换占位值。资料已齐就执行，仅缺字段、权限、完整材料或出现冲突时展开详情。
2. `RUN propose ID JSON`（proposal）。正式变更按意图名单键包裹，by 填实际授权人。普通工作直接填 kind、objective，按需加 role、submission、review。开放组织可直接自定 kind，一次性工作将新增字段写成 submission 字段表，如 {"数量":{"type":"integer"}}。要求独立复核就设 review=true，内核生成复核工作。
3. 工作排队后 `RUN advance ID`。按 claimable 选人，立即 `RUN claim ID --by 参与者 --work W编号`（by、work_id）。ready 仅表示可领，拿到 works 中的完整 claim 才算已领。要求先领取再交接时，确认领取成功后写记忆并停在交接点。
4. 按领取或 resume 中的 template、submission_schema 和验收要求执行。`RUN submit ID CLAIM JSON`（claim、values）。复核由另一参与者依据 material_results 核验，提交 approved 和 reason。根据 outcome 和 next 推进。开放交付用 forms.delivery，选择已采纳的业务成果编号填 results，用 rationale 说明依据。
5. **只有正式 advance 返回 completed=true 才完成。** 预演看 would_complete。按 deliverables 逐项核对 delivered_results 的全文，仅补查缺失的 R 编号，给用户结果及实例号。封存后实例和记忆只读。

## 按需查询、重试和交接

- `RUN context ID --ref 引用` 展开 W/R/H、分区或 operations 中的契约。truncated 给出 ref 或 refs，分页用 next_offset。复用已读静态契约，状态以最新修订为准。
- 拒绝按 code、field、hint、template 修正。需要新事实时用 inspect。已有实例写入可带 request_id（--request-id），丢失响应后用相同参数及编号重放。reused 属于历史修订。
- `RUN memory ID --content 'Markdown'` 保存交接说明。更新要带 memory_id、version 和新全文。确认回执后交接实例和记忆编号，业务决定写入正式状态。
- 编译候选用 compile 读取契约，带 definition、version 预演再登记。definitions 比较，activate 加 definition_id 和 trial 试跑。详见[编译](references/compilation.md)、[契约](references/contracts.md)、[工具](references/tools.md)、[创作](references/authoring.md)、[约束](references/constraints.md)和[测试](references/testing.md)。
