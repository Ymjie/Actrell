# Actrell 文档

第一次使用，从[接入现有 Agent](getting-started.md)开始。想了解模型和运行时各自做什么，读[系统架构](architecture.md)。

## 使用 Actrell

| 想做的事 | 入口 |
| --- | --- |
| 给 Agent 安装 Skill，设置工作目录和存储 | [安装与配置](getting-started.md) · [通用 Skill](../actrell/SKILL.md) |
| 从头跑一次完整任务 | [称重与交付](examples.md#称重与交付) · [领取与原值交付](examples.md#领取与原值交付) |
| 让另一个会话接手，处理冲突或中断 | [接续与恢复](../actrell/references/recovery.md) |
| 多人分工、共享依据或转交任务 | [双图黑板案例](examples.md#双图黑板) · [多 Agent 协作](../actrell/skills/actrell-multi-agent/SKILL.md) · [署名与交接](../actrell/references/participation.md) |
| 把 Actrell 接入自己的工具 | [运行协议](../actrell/skills/actrell-protocol/SKILL.md) · [CLI](../actrell/references/cli.md) · [Python 与 MCP](../actrell/references/tools.md) |

## 编写工作架构

- **从一个目标开始**。选择交给模型的判断、需要强制的顺序和交付来源。[架构设计](../actrell/skills/actrell-design/SKILL.md) · [字段规格](../actrell/references/contracts.md#字段规格) · [审稿示例](../actrell/references/compilation.md#声明)
- **扩展业务能力**。按当前材料生成操作，编写可复算的条件，管理实例私有数据。[Python 扩展](../actrell/references/authoring.md) · [指引与问题定位](../actrell/references/guidance.md)
- **验证和发布**。用历史委托检查声明变更，从原文核对程序包并试跑。[查询与回放](../actrell/references/cli.md#查询与回放) · [编译与核对](../actrell/references/compilation.md) · [管理命令](../actrell/skills/actrell-cli/commands.md)

## 开发与版本

[开发指南](development.md) · [版本记录](CHANGELOG.md) · [各版本验收](acceptance/) · [历史设计方案](archive/)

验收记录中的命令对应各自版本。历史方案中用代码标出的旧路径供查阅当时的实现。
