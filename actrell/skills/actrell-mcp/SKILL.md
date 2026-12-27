---
name: actrell-mcp
description: 通过 MCP 接入 Actrell。核对工具绑定、传递原生对象、读取结构化回执或排查 stdio 连接时使用。
---

# MCP 接入

从工具列表核对描述中的固定项目。取[共用请求表](../../SKILL.md#按意图选请求)的一行，调用对应工具。

~~~text
工具名  actrell_<命令>
参数    <完整 JSON 对象>
~~~

直接传对象。读取 structuredContent 或等价文本其中一份，isError 时也按[共用回执](../../SKILL.md#按回执推进)处理。按当前 actions 判断可用操作。

绑定不明或断线时，核对项目、本人凭据目录和上次写入，再重连或用 [CLI](../actrell-cli/SKILL.md) 接续。[注册、SDK 诊断与可选流程工具](../../references/tools.md#选装本地-mcp)
