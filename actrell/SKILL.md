---
name: actrell
description: 用户指定 Actrell、要求按架构开展工作、接续实例或编译与评估组织架构时使用。
---

# Actrell 宿主指南

在业务项目根目录调用本文件同目录的 `run`，下文记作 RUN。保持项目工作目录，按需用 `RUN config` 核对用户架构库和实例位置。JSON 可用 `-` 从标准输入读取。

## 进入任务

- 接续用 `RUN context ID`，指定记忆加 `--memory M`。`RUN instances` 列出本项目实例，`RUN trials` 查找独立试跑。两者均用回执中的 instance_id 接续。
- 新任务用 `RUN architectures` 发现来源，用 `RUN architectures NAME` 读取原文。重名选 qualified_name。需要执行外部 Python 时，先让用户核对代码来源和版本，取得明确授权后才可按 authorization 操作。
- 已有 definition_id 时按 template 填本次输入，直接按 activate 提示启动。首次只有原文时按 guidance 生成可复用定义，按需查看 extraction_command。用 `--check` 核对再正式激活，保存 instance_id。

## 持续执行

1. `RUN advance ID` 检查进度、验收缺口和可用操作。根据用户目标、架构规则和当前事实自主分工，决定下一步。
2. `RUN context ID --ref 引用` 展开材料或 operations 中的完整契约键。按 template 填写。列表有 next_offset 时用 `--offset 数字` 接续。
3. `RUN propose ID JSON` 提出工作、组织调整、正式事项或交付候选。工作排队后先 advance，再按就绪状态领取。
4. `RUN claim ID --by 参与者` 领取工作。可指定 `--work W编号` 或 `--limit 数量`。按冻结契约自行执行或分派，核对语义。
5. `RUN submit ID CLAIM JSON` 提交。按 field、hint、inspect 或模板修正拒绝，按 blockers 处理受阻工作。通过后回到 advance。

**只有正式 advance 返回 completed=true 才完成。** 按 deliverables 逐项读取并交付成果。用相同 `--request-id` 和相同参数重放实例写请求，另用 context 读取当前状态。

`RUN memory ID --content 'Markdown'` 保存记忆。`RUN memory ID M` 读取，加 `--version 当前版本 --content '新全文'` 更新。交接实例与记忆标识，业务决定写入正式状态。

## 架构开发

独立编译用 `RUN compile NAME` 获取契约。比较与选版用 `RUN definitions NAME` 查看指引。试跑先用 `RUN definitions NAME --ref ID`，按回执中的 trial 命令与 template 启动。NAME 填架构限定名，业务目标放在输入 JSON 里。按需查阅[创作](references/authoring.md)、[编译](references/compilation.md)、[契约](references/contracts.md)、[约束](references/constraints.md)与[测试](references/testing.md)。
