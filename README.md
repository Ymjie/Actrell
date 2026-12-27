# Actrell

**面向智能体自组织的架构语言与运行时**

[English](README.en.md) · [设计哲学](#设计哲学) · [快速开始](#快速开始) · [架构设计](actrell/skills/actrell-design/SKILL.md) · [版本记录](docs/CHANGELOG.md)

Actrell 让 Agent 把自己解决问题的方法写成可执行、可检验、可演化的架构。

宿主 Agent 在探索中自行生成架构定义，决定如何表达假设、关联证据、组织协作。Actrell 保存每次探索的状态和所用的架构版本。其他 Agent 可以接续推演，也可以用同一段历史检验不同的方法。

## 设计哲学

### 智能的自主性

新的发现可能改变答案，也可能改变问题本身。Agent 始终可以质疑前提、重构问题、调用原有工具。架构约束的是哪些变化可以写入共享状态，探索的方向由模型决定。

### 结构源于问题

同一条证据可以支持多个假说，一个前提的改变也可能动摇整条推导。Agent 可以从一个目标出发，随着理解加深，逐步把这些关系写进架构。

### 方法本身也是假设

选择一种方法，就对问题的结构作出了假设。Actrell 分别保存架构版本与实例历史。Agent 可以用过去的反例检验新规则，找出同一段历史会从哪里开始分岔。

## 工作原理

~~~mermaid
flowchart LR
    U[用户] <-->|自然语言| A[宿主 Agent]
    A -->|生成 · 复用 · 修订| W[架构定义]
    W -->|加载定义| R[Actrell Runtime]
    A -->|按需提交| R
    R -->|状态与反馈| A
    R <--> S[(持久化实例)]
~~~

用 JSON 描述判断准则、状态转换与协作关系，用可选的 Python 扩展实现动态操作和确定性计算。宿主通过 CLI、Python 或 MCP 按需接入。

[系统架构](docs/architecture.md) · [编译与核对](actrell/references/compilation.md) · [双图黑板](actrell/architectures/blackboard/ARCHITECTURE.md)

## 快速开始

准备 Python 3.10+。以 Codex CLI 为例，在本仓库根目录执行以下命令，把 Actrell 安装为独立项目的 Skill。

~~~sh
mkdir -p ../actrell-demo/.agents/skills
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cd ../actrell-demo
codex
~~~

照常和 Agent 对话。宿主自行决定何时使用 Actrell。

> 一个黑箱把 1 映射到 2，把 2 映射到 4。找两条可能的规则，逐条代入验证，记下它们对输入 3 的不同预测。下次我带结果回来。

在同一目录打开新会话，给出新的观测。

> 接着上次的黑箱实验。输入 3 得到 8。哪些猜想被排除了？现在能唯一确定规则吗？请给出依据。

例如，`2ⁿ` 和 `n² − n + 2` 都符合三次观测，到输入 4 时，预测才分开。

## 文档

[安装与接入](docs/getting-started.md) · [跨会话示例](docs/getting-started.md#跨会话示例) · [架构开发](docs/README.md#编写工作架构) · [多 Agent 协作](actrell/skills/actrell-multi-agent/SKILL.md) · [完整文档](docs/README.md)
