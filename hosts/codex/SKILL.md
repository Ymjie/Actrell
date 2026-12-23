---
name: trellis
description: 在 Codex 中接入 Trellis Agent 协作，提供适配器入口和原生会话调用说明。
---

# Trellis 的 Codex 入口

将项目的 `.agents/skills/trellis` 链接到 `../../trellis/hosts/codex`。主会话从项目根目录使用 `.agents/skills/trellis/scripts/trellis`，必要时用 `--project 项目路径` 指定目标项目。脚本优先使用 `TRELLIS_PYTHON`，其次使用项目自带的解释器，再尝试 PATH 中的 `python3.12`。

从项目根目录阅读 `trellis/docs/README.md`，按公共指南创建目标、接单、查询、交接、接班和验收。受委派的 Agent 使用消息里的核心命令。[Trellis 公共指南](../../docs/README.md)

## 宿主能力

在子命令前用 `--available offline,local-files,delegation,control` 报告本轮实际可用的能力。宿主给出余量时，也可提供 `--remaining-slots N` 或 `--remaining-depth N`。主会话和成员分别报告本会话的能力。

## 原生调用

主会话通过实际可用的 Codex 工具执行适配器返回的 `call`。成员从核心返回的 `member_entry` 或 `operation` 取得下级接单入口或会话操作，由本会话的原生工具执行。以原生工具实际返回的会话标识、发送者和结果为准。

需要同步 Codex 原生目标时，`native get` 或 `native create` 返回调用建议。实际创建后用 `native bind --id 真实ID` 绑定。Trellis 目标完成后，用 `native complete --id 真实ID` 取得同步建议。
