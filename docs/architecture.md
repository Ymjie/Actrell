# Actrell 的设计与运行机制

Actrell 把方法本身作为可编程的对象。宿主 Agent 可以从一个目标出发，自行生成架构定义，复用已有架构，或用历史记录检验下一版。运行时以实例为单位保存每一次探索。

## 设计哲学

### 自主性与约束的边界

一个项目架构最少只需要 `goal`。宿主自行选择推理顺序、工具和协作方式。即使实例正在等待一次观测，Agent 也可以重新检查前提、推导其他解释，或设计新的实验。当前视图列出的是此刻能提交给实例的操作。

例如，`intelligence` 可以提示模型逐条核对假设与观测，`flow` 可以规定先登记预测再记录结果。前者依赖模型判断，后者由程序强制执行。若要让运行时逐项验算预测，可以用 Python 钩子实现具体的计算与校验。[智能行为](../actrell/references/authoring.md#智能行为) · [Python 扩展](../actrell/references/authoring.md#可选-python-接口)

### 结构与会话各自演化

**架构**描述可复用的方法。**实例**保存启动时的架构快照、实参、已提交的变化与交付。架构可以逐步引入新的关系和规则，已经启动的实例沿用各自的快照。另一个会话或参与者可从项目清单找到实例，读取原有预测和依据。

当 Agent 准备提交变化时，`view_id` 将提交与它看到的操作、参与者和依据关联起来。其他 Agent 修改了相关依据时，冲突回执会指出变化。正式封存要求当前修订中包含 `finish` 的视图，并在事务内复核交付条件。[视图与恢复](../actrell/references/recovery.md#合并视图)

### 方法本身也是假设

如果新规则要求每条预测都注明适用条件，它会在哪一步改变过去的探索？用候选声明回放历史实例，可以找到原操作第一次被新规则拒绝的位置。这个差异给出了重新审视方法的起点。涉及 Python 的动态行为时，用独立试跑补充证据。[历史回放](../actrell/references/cli.md#查询与回放) · [试跑与选版](../actrell/references/compilation.md#校验试跑和选版)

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
        R->>R: 核验视图、表单和架构条件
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
