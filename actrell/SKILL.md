---
name: actrell
description: 用户指定 Actrell、要求按架构开展工作、接续实例或编译与评估组织架构时使用。
---

# Actrell 宿主指南

优先调用宿主提供的 `actrell_操作名` 原生工具，直接传 JSON 对象。使用命令行时，在业务项目根目录执行本文件同目录的 `run`，以下记作 RUN。JSON 参数可用 `-` 从标准输入读取。两种入口共用回执。下文 ID 对应 instance_id，NAME 对应架构 name。

## 开始或接续

- 接续先用 `RUN context ID`，指定记忆加 `--memory M`（memory_id）。用 instances 找业务实例，trials 找试跑。已领取工作用 W 编号展开，取回原 claim 与提交要求。
- 新任务用 `RUN architectures NAME` 读原文。名称不确定时先用 architectures 列出 qualified_name。外部 Python 需要用户核对来源和版本并明确授权，按 authorization 操作。
- 有 definition_id 时按 input_schema 和 template 填 inputs。首次只有原文时，按 guidance 提取可复用 definition，basis 逐字复制原文（含标点），附 version，把本次实参放在 inputs。用 `RUN activate NAME 输入JSON` 启动，首次编译附 `--definition 定义JSON --version 版本`。先用 check 预演，再正式启动，保存 instance_id。

## 持续执行

1. 启动和接续回执已经包含当前状态。结合委托、规则、gaps 和 blockers 自主分工。用 `RUN context ID --ref 引用` 读取 refs 内的分区、W/R/H 编号或 operations 里的完整契约引用。近期成果见 recent，完整列表用 results。truncated 指向完整内容，分页按 next_offset 继续。
2. 用 `RUN propose ID JSON` 提出工作或变更，原生工具将 template 内容放入 proposal。普通工作直接填 kind、objective，新增提交字段规格写入 submission。正式变更用一个意图名包裹，by 填实际授权人。
3. 排队后先 `RUN advance ID`。ready 列出可领取编号。按委托要求领取时，用 `RUN claim ID --by 参与者 --work W编号`（work_id）领取。省略 work_id 时可用 limit 控制数量。以返回的 claim 确认领取成功。根据冻结的职责、材料和验收要求执行或分派。
4. 按领取模板用 `RUN submit ID CLAIM JSON` 提交，原生工具把字段值放入 values。需要复核时由独立参与者处理。提交后 advance。开放交付按 delivery 契约填写 results 和 rationale，选择已采纳成果，固定交付按规定类型完成。
5. **只有正式 advance 返回 completed=true 才确认完成。** check 预演看 would_complete。封存后实例与记忆均只读，按 deliverables 中的编号逐项读取并交付成果。

拒绝时看 code、field、hint、template 和 inspect，核对并替换占位值。已有实例写入可指定 request_id（CLI 用 --request-id），响应丢失时用原编号和相同参数重放。reused 是历史结果，查询当前状态用 context。

用 `RUN memory ID --content 'Markdown'` 保存交接记忆，更新时提供 memory_id、version 和新全文。交接实例和记忆编号，业务决定写入正式状态。

## 架构开发

独立编译用 `RUN compile NAME` 获取完整契约，definitions 查看或比较候选。试跑先用 `RUN definitions NAME --ref ID`，再按 template 用 activate 并指定 definition_id 和 trial。查阅[编译](references/compilation.md)、[契约](references/contracts.md)、[原生工具](references/tools.md)、[创作](references/authoring.md)、[约束](references/constraints.md)与[测试](references/testing.md)。
