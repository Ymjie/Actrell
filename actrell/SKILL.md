---
name: actrell
description: 当用户指定 Actrell、要求按架构开展工作、接续实例或开发组织架构时使用。
---

# Actrell 宿主指南

在项目根执行本文件同目录的 `run`，下文记作 RUN。用 CLI 回执了解当前组织和可用操作。JSON 参数可用 `-` 从标准输入读取。

## 进入实例

- 接续用 `RUN context ID`，有记忆标识时加 `--memory M`。用 `RUN instances` 找回 ID。
- 新任务用 `RUN architectures` 和 `RUN architectures NAME` 读取原文。按 guidance 和 extraction_command 提取可复用定义，按 activate 提示绑定本次输入。首次可用 `--check` 核对 audit，再正式启动，保存 instance_id。

## 持续执行

1. `RUN advance ID` 检查进展。根据目标、规则、已有成果和缺口自主规划。**只有正式 advance 返回 completed=true 才完成。** 按 deliverables 逐项取回并交付。
2. `RUN context ID --ref 引用` 展开材料或 operations 中的操作契约。按 template 填写。列表有 next_offset 时用 `--offset 数字` 继续。
3. `RUN propose ID JSON` 创建工作、调整组织、登记正式要求或提出交付。随后 advance。
4. `RUN claim ID --by 参与者` 领取。可指定 `--work W编号` 或 `--limit 数量`。按契约自行执行或分派，核对语义。
5. `RUN submit ID CLAIM JSON` 提交。拒绝时按 field、hint、inspect 和模板修正，受阻时检查 blockers 及工作控制。通过后回到 advance。

重试同一写请求用相同 `--request-id 唯一键`。重放反映原操作时的状态，接续前用 context 核对当前事实。

`RUN memory ID --content 'Markdown'` 保存独立记忆。`RUN memory ID M` 读取，追加 `--version 当前版本 --content '新全文'` 更新。交接实例与记忆标识。正式决定写入实例。

开发架构时按需查阅[创作](references/authoring.md)、[契约](references/contracts.md)、[约束](references/constraints.md)与[测试](references/testing.md)。
