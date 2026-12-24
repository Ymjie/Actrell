---
name: trellis
description: 用户要求使用 Trellis 创建、查询或接续工作项时使用。
---

# 使用 Trellis

下文的 `T` 代表宿主提供的命令前缀。执行时替换为实际入口。

- 新建工作项用 `T activate --outcome '目标'`，保存返回的 `work_id`。需要查看项目选项时用 `T discover` 和 `T activate --help`。
- 已有工作项用 `T --work ID context` 接续。已有完整任务说明时直接按说明执行。
- 按返回的 `instructions`、`guidance` 和 `actions` 操作。看到 `usage` 时，填入 `<…>` 所需的值，把命令接在 `T --work ID` 后。用 `T --work ID 动作 --help` 查参数。
- 需要刷新当前动作时用 `T --work ID context --brief`。
- 收到含工作项和身份的专用入口时，保留完整前缀，直接在其后追加动作及参数。
