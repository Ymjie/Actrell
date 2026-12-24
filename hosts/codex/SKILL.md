---
name: trellis
description: 在 Codex 中接入 Trellis Agent 协作，提供适配器入口和原生会话调用说明。
---

# Trellis 的 Codex 入口

将项目的 `.agents/skills/trellis` 链接到 `../../trellis/hosts/codex`。主会话从项目根目录使用 `.agents/skills/trellis/scripts/trellis`，必要时用 `--project 项目路径` 指定目标项目。脚本优先使用 `TRELLIS_PYTHON`，其次使用项目自带的解释器，再尝试 PATH 中的 `python3.12`。

从项目根目录阅读 `trellis/docs/README.md`，按公共指南创建工作项、接单、查询、交接、接班和验收。受委派的 Agent 使用消息里的核心命令。[Trellis 公共指南](../../docs/README.md)

接班已完成的工作项时，先执行 `trellis --work ID status --brief` 核对签收 ID、文件名、摘要及 `delivery_issues`。需要追溯具体版本时，用 `artifacts --detail --ref 版本` 单查，多个版本可重复 `--ref`。[结果登记与签收](../../docs/guides/delivery.md)

## 宿主能力

Codex 按实际工具与授权决定是否执行原生调用建议。宿主给出并发或层级余量时，可传 `--remaining-slots N` 或 `--remaining-depth N`。启动失败后，用 `team` 核对未绑定委派，确认宿主未创建会话时用 `withdraw` 再安排。

## 原生调用

主会话通过实际可用的 Codex 工具执行适配器返回的 `call`。成员从核心返回的 `member_entry` 或 `operation` 取得下级接单入口或会话操作，由本会话的原生工具执行。以原生工具实际返回的会话标识、发送者和结果为准。

每次创建成员成功后，用返回的 ID 立即执行 `bind --assignment 委派ID --session-id 实际标识`，再启动下一位成员或继续计算。成员会在绑定完成后开始工作，因此绑定可以紧跟创建，成员计算仍可并行。

`activate` 会保存 Trellis 工作项。任务另有 Codex 原生目标同步需求且本会话已确认具备 `native-sync` 时，`native get` 或 `native create` 返回调用建议。实际创建后用 `native bind --id 真实ID` 绑定，Trellis 工作项完成后用 `native complete --id 真实ID` 取得同步建议。
