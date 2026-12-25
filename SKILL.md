---
name: trellis
description: 用户要求使用 Trellis 创建、查询或接续工作项时使用。
---

# 使用 Trellis

下文的 T 代表宿主提供的命令前缀。执行时替换为实际入口。

- 新建工作项用 T activate --outcome '目标'，保存返回的 work_id。需要查看项目选项时用 T discover 和 T activate --help。
- 已有工作项用 T --work ID context 接续。读取返回的 instructions 和 groups。
- 先用 T --work ID help 查看接口分组，再用 T --work ID help 接口名 查看参数和示例。也可以直接执行接口，CLI 会按架构契约校验参数。
- 成员收到专用入口后保留完整前缀，先执行 context --wait-bound 15 等待绑定，再按同一套 help 和 context 接口协作。
- LLM 自己判断协作顺序。Trellis 记录授权、状态、回复、交接和验收，不通过下一步提示阻断会话。
