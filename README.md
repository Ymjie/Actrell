# Actrell

**增强现有 Agent 的可编程运行时**

[English](README.en.md) · [快速开始](#快速开始) · [设计哲学](#设计哲学) · [架构开发](docs/README.md#编写工作架构) · [版本记录](docs/CHANGELOG.md)

Actrell 为你正在使用的 Agent 增加了跨会话接续、流程校验和协作能力。你照常提出需求，Agent 自行判断何时需要保存进度、复用已有方法，或为这次任务设计一套新规则。

例如，你说“以后这类稿件核准后才能交付”。Agent 可以把这条要求写进可复用的工作架构。每次审稿时，Agent 判断数据能否支撑结论，Actrell 检查稿件是否已经核准。

~~~mermaid
flowchart LR
    U[用户] -->|提出需求| A[宿主 Agent]
    A -->|答复与交付| U
    A -->|生成或复用| W[工作架构]
    W -->|JSON · 可选 Python| R[Actrell Runtime]
    A -->|read · start · act| R
    R -->|状态与可用操作| A
    R --> S[(持久化实例)]
~~~

## 设计哲学

**保留模型的判断空间**

一份架构可以从一个目标开始。遇到必须遵守的次序，就声明流程。需要复算的条件，可以写成 Python。至于先查哪条线索、何时改变方向，Agent 可以根据新证据决定。

**让工作拥有独立于会话的生命周期**

需要接续的委托会保存为独立实例，记录启动时的架构和已提交的进展。换个会话，接手者依然能查到上次退回的稿件、理由和下一步可做的事。

**让工作方法也能接受检验**

给审稿流程增加“必须附上数据来源”这条规则后，可以用历史稿件回放新声明，找出哪些稿件会在哪一步被拦下，再决定是否采用新版。

[深入了解运行机制 →](docs/architecture.md)

## 快速开始

准备 Python 3.10+ 和支持项目 Skill 的 Agent。以 Codex CLI 为例，在本仓库根目录执行以下命令，创建一个独立的示例项目。

~~~sh
mkdir -p ../actrell-demo/.agents/skills
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cd ../actrell-demo
codex
~~~

**先把稿件交给 Agent**

> 以后这类技术稿都要先核实数字，核准后才能交付。延迟报告里写着“平均延迟从 200 ms 降至 150 ms，降低了 50%”。帮我审一下，有问题就退回，记下理由，等我改完再继续。

**在同一项目开启新会话**

> 接着审上次那篇延迟报告。我把降幅改成了 25%，请复审，通过后把定稿给我。

第一轮，Agent 应指出 50 ms 是减少的时间，降幅是 25%。第二轮，它应能找回原稿和退回理由，核对后交付修改过的句子。

## 文档

[安装与配置](docs/getting-started.md) · [完整案例](docs/examples.md) · [CLI](actrell/references/cli.md) · [Python 与 MCP](actrell/references/tools.md) · [多 Agent 协作](actrell/skills/actrell-multi-agent/SKILL.md) · [开发指南](docs/development.md)
