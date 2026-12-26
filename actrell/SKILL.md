---
name: actrell
description: 用户指定 Actrell、要求按架构开展工作、接续实例或编译与评估组织架构时使用。
---

# Actrell 宿主指南

优先用原生工具 `actrell_操作名`，直接传 JSON。命令行在项目根目录执行本文件同目录的 `run`（下文 RUN），JSON 可用 - 从标准输入读取。ID 是 instance_id，NAME 是架构 name。

## 选择一个入口

每次查询前明确缺少哪项事实。常规任务凭本页和最新回执直接执行。forms、claimable、resume、material_results、delivered_results 已覆盖的内容，跳过对应的 contracts、W、R 和状态复查。

- 接续：直接 RUN context ID，附 --memory M（memory_id）一次读取交接。resume 含有效 claim，按其冻结要求执行。多份任务从 resume_choices 选 W 读取。以当前状态核对记忆。缺 ID 才查 instances 或 trials。
- 新委托或复用已有定义：第一步 RUN architectures NAME。读 original，外部 Python 按 authorization 请求用户明确授权。已有 definition_id 就直接 RUN activate NAME 输入JSON（inputs）。启动回执已是 context，下一步按 forms 提议。
- 首次执行：首次编译由 activate 内联完成，同传 definition、version（CLI 附 --definition、--version）和 inputs，先 check，成功后原参数去掉 check 正式启动，自动登记首版。仅单独管理候选时用 compile、definitions。
- 定义按原文写通用 goal、basis、rules，短原文可整段逐字放入 basis 数组。初始角色放 roles，按角色名映射到含 duties 的对象。按 capabilities.authority 选择权限键。定义中的 inputs 是字段表，本次数据放启动实参。

## 从当前回执直接行动

1. 结合目标、规则、gaps、blockers 自主决定分工和交付。按 forms 中的 template 填写，替换占位值。增设角色后可直接提议工作，交付模板在成果采纳后给出。
2. `RUN propose ID JSON`（proposal）。按下方示例区分角色和工作。开放组织可直接自定 kind。requirements 和 acceptance 填字符串数组。一次性工作的新增字段规格写入 submission，无需预建工作类型。
3. 工作排队后 `RUN advance ID`。按 claimable 选人，立即 `RUN claim ID --by 参与者 --work W编号`（by、work_id）。ready 仅表示可领，拿到 works 中的完整 claim 才算已领。要求先领取再交接时，确认领取成功后写记忆并停在交接点。
4. 按领取或 resume 中的 template、submission_schema 和验收要求执行。`RUN submit ID CLAIM JSON`。CLI 的 JSON 直接填字段对象，原生工具的 values 接收该对象。复核由另一参与者依据 material_results 核验，提交 approved 和 reason。根据 outcome 和 next 推进。开放交付用 forms.delivery，填 {"delivery":{"by":"实际授权人","results":["成果编号"],"rationale":"选择依据"}}，更新时带模板中的 version。
5. **只有正式 advance 返回 completed=true 才完成。** 预演看 would_complete。按 deliverables 逐项核对 delivered_results 的全文，仅补查缺失的 R 编号，给用户结果及实例号。封存后实例和记忆只读。

## 提议怎么填

以下每行是一次提议的内容。CLI 将整行作为 JSON 参数，原生工具把整行作为 proposal 的值。按当前 forms、委托和授权替换内容。

~~~json
{"role":{"name":"撰稿人","duties":"编写文稿","participants":["小林"],"by":"负责人"}}
~~~

~~~json
{"kind":"草稿","objective":"写出文稿","role":"撰稿人","submission":{"正文":{"type":"string"}},"review":true}
~~~

工作直接从 kind 开始，省略 work 外壳和 by。执行者在 claim 时指定。独立复核只需 review=true，指定 reviewer 时只能填已存在的复核角色名。变更的 by 总在角色、交付等对象内部。

## 按需查询、重试和交接

- `RUN context ID --ref 引用` 展开 W/R/H、分区或 operations 中的契约。truncated 给出 ref 或 refs，分页用 next_offset。复用已读静态契约，状态以最新修订为准。
- 拒绝按 code、field、hint、template 修正。需要新事实时用 inspect。已有实例写入可带 request_id（--request-id），丢失响应后用相同参数及编号重放。reused 属于历史修订。
- `RUN memory ID --content 'Markdown'` 保存交接说明。更新要带 memory_id、version 和新全文。写入回执已确认保存，直接交接实例和记忆编号，业务决定写入正式状态。
- 编译候选用 compile 读取契约，带 definition、version 预演再登记。definitions 比较，activate 加 definition_id 和 trial 试跑。详见[编译](references/compilation.md)、[契约](references/contracts.md)、[工具](references/tools.md)、[创作](references/authoring.md)、[约束](references/constraints.md)和[测试](references/testing.md)。
