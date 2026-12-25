---
name: trellis
description: 用户要求使用 Trellis 创建、查询或接续工作项时使用。
---

# 使用 Trellis

下文的 `T` 代表宿主提供的命令前缀。执行时替换为实际入口。

- 用 `T discover` 查看架构说明和项目默认值，`T activate --architecture 名称 --help` 查看所选架构的启动参数。
- 用 `T activate --architecture 名称 --outcome '目标'` 创建工作项，保存返回的 `work_id`。用户指定架构时加 `--by user`。使用项目默认架构时可省略 `--architecture 名称`。
- 接续已有工作项时执行 `T --work ID context`。根据 `instructions`、当前状态和用户目标自行安排工作。
- `groups` 给出当前接口分组。用 `T --work ID help 分组` 查可用操作，用 `T --work ID help 接口名` 查参数、目标和示例。例如团队工作项中可先查 `help 协作`，再查 `help delegate`。
- 成员收到完整任务时按任务执行。只有专用入口时保留完整前缀，追加 `context --wait-bound 15` 等待绑定，再沿用该前缀查询和提交。
