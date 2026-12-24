---
name: trellis
description: 用户指定 Trellis 或项目协作架构时，从项目入口创建或接续工作项。
---

# 进入 Trellis

在项目根目录运行 `.agents/skills/trellis/scripts/trellis discover` 查看可用架构。使用同一入口的 `activate --outcome '目标'` 创建工作项，用户指定架构时加 `--architecture 名称 --by user`。

已有工作项用 `--work ID context` 接续。收到成员专用入口时使用完整前缀和 `context --wait-bound 15`。按返回的 `guidance.next` 和当前可用动作继续。
