---
name: actrell-mcp
description: 通过 MCP 接入 Actrell。核对工具绑定、传递原生对象、读取结构化回执或排查 stdio 连接时使用。
---

# MCP 接入

核对工具描述中的固定项目。从[协议](../actrell-protocol/SKILL.md)取命令和对象。

~~~text
工具名  actrell_<命令>
参数    <完整 JSON 对象>
~~~

直接传对象。读取 structuredContent 或等价文本其中一份，isError 时也读回执。

绑定不明或断线时先核对服务配置再重连。[注册、SDK 诊断与可选流程工具](../../references/tools.md#选装本地-mcp)
