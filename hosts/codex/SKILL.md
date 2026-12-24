---
name: trellis
description: 在 Codex 中接入 Trellis Agent 协作，提供适配器入口和原生会话调用说明。
---

# Trellis 的 Codex 入口

将项目的 `.agents/skills/trellis` 链接到 `../../trellis/hosts/codex`。主会话从项目根目录使用 `.agents/skills/trellis/scripts/trellis`，必要时用 `--project 项目路径` 指定目标项目。脚本优先使用 `TRELLIS_PYTHON`，其次使用项目自带的解释器，再尝试 PATH 中的 `python3.12`。

从项目根目录阅读 `trellis/docs/README.md`，按公共指南创建工作项、接单、查询、交接、接班和验收。受委派的 Agent 使用消息里的核心命令。[Trellis 公共指南](../../docs/README.md)

接班已完成的工作项时，先执行 `trellis --work ID status --brief` 核对签收 ID、文件名、摘要及 `delivery_issues`。需要追溯具体版本时，用 `artifacts --detail --ref 版本` 单查，多个版本可重复 `--ref`。[结果登记与签收](../../docs/guides/delivery.md)

## 宿主能力

在项目根目录用 `python3.12 -IBS trellis/hosts/codex/hooks.py status` 检查项目接入。将 `status` 换成 `enable` 或 `disable` 可启停项目 Hooks。启用后由 Codex 加载并信任该项目的命令。已有的其他 Hook 配置会保留。

Codex 按实际工具与授权决定是否执行原生调用建议。宿主给出并发或层级余量时，可传 `--remaining-slots N` 或 `--remaining-depth N`。启动失败后，用 `team` 核对未绑定委派，确认宿主未创建会话时用 `withdraw` 再安排。

## 原生调用

主会话通过实际可用的 Codex 工具执行适配器返回的 `call`。成员从核心返回的 `member_entry` 或 `operation` 取得下级接单入口或会话操作，由本会话的原生工具执行。以原生工具实际返回的会话标识、发送者和结果为准。

创建成员时保留 `call.arguments.message` 中的完整标记和入口。Hooks 能关联父线程与创建回执时自动绑定，已绑定的成员可直接收到首轮任务。V2 创建回执提供完整任务路径。出现 `awaiting-thread` 时，成员首次从 Bash 执行完整入口，Hook 核验工作项、委派、成员凭据及关联线程。启动早于绑定时，成员按消息执行 `context --wait-bound 15`。

成员结束一轮后用 `team --detail` 查看原话和实际版本。选择 `reply_id` 和采纳的版本完成交接。若宿主没有送达该轮回复，核对发送者后用 `receive` 补录。接班时 `SessionStart` 按已关联的线程恢复工作摘要，多个候选时按 `choose_work` 选择。

App Server 客户端可将每条 `item/completed` 或带完整结果的 `turn/completed` 通知作为 JSON 送入 `python3.12 -IBS trellis/hosts/codex/hooks.py event` 的标准输入。V2 用 `task_name` 控制成员，用 `agentThreadId` 识别实际线程。

`team` 显示 `created` 时用 `python3.12 -IBS trellis/hosts/codex/hooks.py recover --work 工作项ID` 继续绑定。`awaiting-creation-receipt` 说明还需核对真实创建结果。手动接续时用 `bind --assignment 委派ID --session-id 实际标识 --thread-id 线程ID`。确认已有创建结果时沿用原会话。

`activate` 会保存 Trellis 工作项。任务另有 Codex 原生目标同步需求且本会话已确认具备 `native-sync` 时，`native get` 或 `native create` 返回调用建议。实际创建后用 `native bind --id 真实ID` 绑定，Trellis 工作项完成后用 `native complete --id 真实ID` 取得同步建议。
