---
name: actrell
description: 当用户指定 Actrell、要求按架构开展工作、接续实例或开发组织架构时使用。
---

# Actrell 宿主指南

在项目根目录执行本文件同目录的 `run`，下文记作 RUN。其他目录在子命令前加 `--project 项目路径`。JSON 参数可用 `-` 从标准输入读取。用 CLI 回执操作实例。

## 启动或接续

- 已有实例，先 `RUN context ID`，有记忆标识则加 `--memory M`。用 `RUN instances` 找回 ID。`--ref original` 和 `--ref definition` 是实例创建时的原文和定义。
- 新任务运行 `RUN architectures` 和 `RUN architectures NAME`，理解组织目标、授权和验收。已登记时按输入模板启动。首次由你按 guidance、extraction 和需要的 capabilities 从原文提取可复用定义，用 `RUN architectures NAME --ref extraction` 查询完整契约。给未命名的数据自行命名，保留原文允许的开放范围。
- `RUN activate NAME '本次输入JSON'`。首次追加 `--version 返回的版本 --definition '定义JSON'`。可加 `--check` 核对 audit，检查原文中的要求和可选场景，再正式启动并保存 instance_id。当前任务的具体值放在输入中。

## 执行循环

1. 调用 `RUN advance ID`，根据目标、规则、组织事实、已有成果和缺口自主决定下一步。**只有正式 advance 返回 completed=true 才完成。** 按 deliverables 逐一取回成果交付。封存后只能查询和重放。
2. `RUN context ID --ref 引用` 展开工作、成果或其他正式记录。按 operations 提供的引用查询当前操作契约，例如 `--ref contracts/propose/work`。列表有 next_offset 时用 `--offset 数字` 继续。
3. 用 `RUN propose ID '按模板填写的JSON'` 创建工作、调整组织、记录正式决定或提出交付。按需分批安排，随后 advance。新增的强制要求应正式登记。
4. `RUN claim ID --by 参与者` 领取，可加 `--work W编号` 或 `--limit 数量`。按分工、材料和验收要求自行执行或分派，核对语义。待领为空时查看活动工作和阻塞原因。
5. `RUN submit ID CLAIM '字段值JSON'` 按领取的 template 直接提交。用 W 编号取回领取详情，工作控制查 `contracts/submit`。通过后回到 advance。

拒绝时按 field、message 和 hint 修正，必要时刷新版本与引用。同一写请求用 `--request-id 唯一键` 重试，`--expected-revision 修订号` 检查并发变化。预演产生的凭据和完成预测只供核对。

## 会话交接

`RUN memory ID --content 'Markdown'` 创建记忆。`RUN memory ID M` 读取，追加 `--version 当前版本 --content '新全文'` 更新。封存前保存思路、待办和引用，交接 ID 及 M。正式事实以实例记录为准。

开发架构时按需查阅[创作](references/authoring.md)、[契约](references/contracts.md)、[约束](references/constraints.md)与[测试](references/testing.md)。
