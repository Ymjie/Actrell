---
name: actrell-mcp
description: 通过 MCP 接入 Actrell。核对服务项目、调用原生工具、解析结构化回执或处理 stdio 连接中断时使用。
---

# MCP 接入

## 连接条件

从 tools/list 核对工具描述中的固定项目，选择绑定当前项目且有本人凭据访问权限的服务。服务启动时用 --project "<项目>" --profile "<配置名>" mcp 固定项目与参与者，默认 default。注册与诊断见[部署手册](../../references/tools.md#选装本地-mcp)。

生成或修订架构前通读[架构设计](../actrell-design/SKILL.md)，也可用 `actrell_read {"ref":"authoring"}` 获取全部声明与程序能力。项目声明用宿主文件能力写入服务项目的 directory。缺少写入能力时提供完整文件及目标路径，待文件就绪后按名称启动。

## 请求映射

取[协议](../actrell-protocol/SKILL.md#按意图选请求)的一行。工具名为 `actrell_<命令>`，arguments 直接用该行 JSON 对象。空请求传 {}。项目由服务绑定。核对工具的 inputSchema 与本次请求。

若服务绑定实例并额外公布 actrell_do_ 工具，从工具描述核对实例和操作。仅当两者匹配当前菜单时可用，传同一个 act 对象并去掉已绑定的 action。缺少匹配工具时使用通用 act。工具清单描述可调用接口，每一步业务可用性取自当前视图。[静态工具](../../references/tools.md#视图与流程工具)

## 结果与断线

1. 优先读 structuredContent，仅有文本时解析一次 JSON。isError=true 也读取业务回执。
2. 收到对象按[视图规则](../actrell-protocol/SKILL.md#按回执推进)继续。遇到拒绝或断线按[异常分支](../actrell-protocol/SKILL.md#异常分支)核实提交结果。
3. 重连后重新核对项目与身份。跨入口重放静态工具请求时恢复原绑定的操作名，沿用原视图。
