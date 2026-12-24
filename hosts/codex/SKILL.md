---
name: trellis
description: 在 Codex 中接入 Trellis，使用项目入口、Hooks 和原生会话工具。
---

# Codex 接入

在项目根目录将 `.agents/skills/trellis` 链接到 `../../trellis/hosts/codex`。使用 `.agents/skills/trellis/scripts/trellis` 作为入口。脚本依次查找 `TRELLIS_PYTHON`、项目解释器和 PATH 中的 `python3.12`。

从入口帮助和[能力文档](../../docs/README.md)获取用法。已有会话使用收到的完整入口和运行时 `context`，按当前身份读取指引、可用动作及参数。

## 项目 Hooks

从项目根目录运行 `python3.12 -IBS trellis/hosts/codex/hooks.py status` 检查接入。将 `status` 换成 `enable` 或 `disable` 启停 Hooks，按 Codex 提示加载并信任项目配置。

## 原生调用与回执

按实际授权调用 `call.tool`，原样传入 `call.arguments`。保留消息中的关联标记和完整入口。以原生工具返回的标识、发送者和结果为准。

Hooks 通过父线程和工具调用 ID 关联创建回执。V1 使用 `agent_id`，V2 使用返回的任务路径控制会话，使用 `agentThreadId` 识别线程。线程信息缺失时，从 Bash 执行消息里的完整入口供 Hook 核验。以实际线程和轮次 ID 关联回复。

App Server 可将 `item/completed` 或带完整结果的 `turn/completed` 通知作为 JSON 送入 `python3.12 -IBS trellis/hosts/codex/hooks.py event` 的标准输入。
