# Actrell 的设计与运行机制

一篇技术稿需要复审。编辑可以要求“结论有证据支撑”，也可以规定“核准后才能交付”。前者需要读懂材料，后者可以由程序逐次检查。Actrell 允许作者把两种要求写进同一份工作架构。

## 设计哲学

### 保留模型的判断空间

一个项目架构最少只需要 `goal`。当调查方向取决于刚找到的证据时，Agent 可以先提假设、找反例，或等待补件。作者可以通过 `intelligence` 指出某个操作要回答的问题和判断标准。

对审稿而言，作者可以规定待审阶段只开放退回和核准，把稿件是否可信留给审稿者。在 `flow` 中，只有通过状态允许 `finish`。若要重算数字、检查材料版本或按现有数据生成操作，还可以给架构包增加 Python 扩展。[审稿声明](../actrell/references/compilation.md#声明) · [智能行为](../actrell/references/authoring.md#智能行为)

### 让工作拥有独立于会话的生命周期

**架构**描述可重复使用的方法。**实例**保存一次委托的实参、启动时的架构快照、已提交的变化与交付。换会话时，Agent 从项目清单定位原实例，读取退回理由和最新稿件，按当时的审稿规则继续。

每次读取都有自己的视图。提交时携带 `view_id`，运行时据此核对参与者、可用操作和相关依据。若另一位编辑改了依据，审稿者可从冲突回执定位变化。正式封存要求当前修订中包含 `finish` 的视图，并在事务内复核交付条件。[视图与恢复](../actrell/references/recovery.md#合并视图)

### 让工作方法也能接受检验

假设团队打算把“附上数据来源”改为送审的必填项。可以先查看真实委托走过的路径，再用候选声明回放曾被退回的稿件，找到第一个缺少来源的步骤。回放验证已发生的操作能否通过新规则。若判断依赖 Python 的动态行为，用独立试跑补充证据。[历史回放](../actrell/references/cli.md#查询与回放) · [试跑与选版](../actrell/references/compilation.md#校验试跑和选版)

## 一次提交如何生效

~~~mermaid
sequenceDiagram
    participant A as Agent
    participant R as Actrell
    participant S as 实例存储
    A->>R: start（架构名、本次实参）
    R->>S: 固定快照，创建实例
    R-->>A: 实例号、当前操作、视图号
    A->>R: act（视图号、操作、填写值）
    R->>S: 加载当前修订和请求回执
    alt 已成功的原请求
        R-->>A: 返回原结果
    else 提交新操作
        R->>R: 核验视图、表单和业务条件
        R->>S: 成功时提交新修订与回执
        R-->>A: 新视图、交付或修正指引
    end
    A->>R: read（实例号）
    R-->>A: 当前进度或正式交付
~~~

请求发出后若连接中断，调用者可用原身份和原参数重放 `act`。每次带实参的 `start` 都会新建实例，响应丢失时应先核对实例清单。[中断处理](../actrell/references/recovery.md#切换入口或连接中断)

## 源码导览

| 模块 | 职责 |
| --- | --- |
| [tools](../actrell/tools/) | CLI 和 MCP 接入，向 Python 宿主提供工具清单与调用接口 |
| [runtime](../actrell/runtime/) | 通过 Runtime 组织实例创建、读取、提交、交接、恢复与封存 |
| [catalog](../actrell/catalog/) | 查找架构，管理内容版本、定义、审核和代码授权 |
| [extensions](../actrell/extensions/) | 提供 Context、Reference 和私有数据库工具，加载快照内的 Python 钩子 |
| [interaction](../actrell/interaction/) | 生成操作表单、判断指引和拒绝后的局部帮助 |
| [kernel](../actrell/kernel/) | 定义字段、错误、请求标识、实例快照与事务契约 |
| [storage](../actrell/storage/) | 实现 File 和 SQLite 后端，持久化实例与回执 |
| [architectures](../actrell/architectures/) | 提供可显式选择的双图黑板参考架构 |

## 两种数据的提交边界

运行时将实例和回执写入项目后端。架构可以把小量状态保存在 `ctx.state`，也可以在 `ctx.data_dir` 管理自己的业务数据。例如，项目用 File 存实例时，黑板仍可用 SQLite 保存事实、判断和依赖。

架构的数据库和项目后端分别提交。`actrell.extensions.sqlite.Database.apply` 在同一笔业务事务内保存请求号、结果和状态。若业务写入成功后进程中断，恢复时能取回已提交的结果，继续完成实例提交。[私有 SQLite](../actrell/references/authoring.md#私有-sqlite) · [双图黑板原文](../actrell/architectures/blackboard/ARCHITECTURE.md)
