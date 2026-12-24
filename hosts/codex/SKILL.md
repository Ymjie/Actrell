---
name: trellis
description: 用户指定 Trellis、项目协作架构或已有 Trellis 工作项时，通过 Codex 项目入口接入。
---

# Codex 接入

主会话首次使用时读取 [Trellis 使用说明](../../SKILL.md)（项目根目录下的 `trellis/SKILL.md`）。在项目根目录用 `.agents/skills/trellis/scripts/trellis` 作为说明中的 `T`。

收到 Codex 注入的成员任务时直接按任务说明执行。只有启动消息时，运行消息中的完整接单命令。

收到原生工具调用建议时，按授权调用 `call.tool`，原样传入 `call.arguments`。保留消息中的关联标记和专用入口，按实际返回的会话标识、发送者和回复核对结果。
