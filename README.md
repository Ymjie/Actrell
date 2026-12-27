<p align="center">
  <img alt="Actrell" src="./assets/logo.png" width="120">
</p>

<h1 align="center">Actrell</h1>

<p align="center"><strong>面向智能体自组织的架构语言与运行时</strong></p>

<p align="center">
  <a href="README.en.md">English</a> ·
  <a href="#黑箱实验为什么还漏了六次故障">黑箱实验</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#设计哲学">设计哲学</a> ·
  <a href="docs/CHANGELOG.md">版本记录</a>
</p>

Actrell 让宿主 Agent 在解决问题时自主生成架构，定义如何组织协作、保留证据和验证结论。Agent 可以运行这套方法，用过去的失败检验它，再把改进后的版本带到下一个项目。

## 黑箱实验，为什么还漏了六次故障？

> 渲染器有 6 个开关，某些组合会花屏。测试结果会分批回来。请找出能稳定复现的最小条件，留下足够的证据，让下一轮测试也能用这套方法。

我们让 Codex 用两批模拟数据做了一次排查。**找到一种能稳定复现故障的办法，怎么知道还有没有别的触发条件？**

**Agent 自己设计排查方法。** 它写了一段 Python 程序寻找触发条件，同时生成了[第一版架构](docs/examples/renderer-v1.json)，定义每批测试该留下哪些依据、补测时如何复核、何时能封存结论。

[首批](docs/examples/首批.csv) 32 组里，HDR 和 MSAA 同时开启，恰好解释了全部 8 次花屏。但所有测试都关闭了异步上传。Agent 把这处盲点、证据行和复算命令写进 Actrell，等待补测。

**新会话找到了反例。** Agent 从 Actrell 取回上次的判断和复算命令，用 Python 对照全部 64 组配置。[补测中的第 5 号配置](docs/examples/补测.csv)关掉了 HDR 和 MSAA，依然花屏。

| 用同一批 64 组配置检验 | 解释的花屏 | 漏报 | 误报 |
| --- | ---: | ---: | ---: |
| 仅用首轮条件 | 16 / 22 | 6 | 0 |
| 加上新发现的条件 | 22 / 22 | 0 | 0 |

第二条触发路径是**关闭帧同步，同时开启异步上传和纹理压缩**。它命中 8 组，其中 2 组与第一条重合。

**Agent 把这次发现写进排查方法。** 第一版只要求概述覆盖情况。Agent 改成四项必填证据，分别记录测试范围、漏报、误报和每个开关不可省略的理由。它用候选架构回放旧实验。Actrell 在「形成定论」这一步指出旧记录缺少单独的覆盖范围，补齐证据后，新记录通过了回放。

**另一个项目能继承什么？** 我们把[第二版架构](docs/examples/renderer-v2.json)复制到空项目，试着只省略误报统计。Actrell 退回了结论。补上「42 组正常配置中误报 0 组」及核对依据后，结论成功封存。整个过程无需重述上次排查的教训。

## 快速开始

准备 Python 3.10+ 和 Codex CLI。在本仓库根目录执行以下命令，把通用 Skill 和首批测试数据放进一个新项目。

~~~sh
mkdir -p ../actrell-demo/.agents/skills
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cp docs/examples/首批.csv ../actrell-demo/
cd ../actrell-demo
codex
~~~

> 先看首批.csv。请为这六个开关设计一套可复用的黑箱排查架构，找出引发花屏的最小开关组合，保存证据，等我给你第二批数据。

把仓库中的 [补测.csv](docs/examples/补测.csv) 复制到 `actrell-demo`，在该目录开启新会话。

> 现在看补测.csv。上次的解释漏掉了什么？请完善架构，让以后的每次排查都能检查这种遗漏。用旧记录检验新版，再给出完整的复现条件。

宿主按需使用 Actrell。[CLI 与 MCP](docs/getting-started.md) · [架构开发](actrell/skills/actrell-design/SKILL.md) · [多 Agent 协作](actrell/skills/actrell-multi-agent/SKILL.md)

## 设计哲学

**探索保持开放。** 新的发现可以改变问题本身。Agent 自由选择工具、推理路径和协作方式，架构规定哪些变化可以提交。

**知识独立于会话。** 每次探索都有自己的状态、证据和架构快照。参与者可以更替，判断的依据仍可追溯。

**方法本身也是假设。** 同一段历史可以检验多种方法。它们第一次作出不同判断的地方，往往最值得重新审视。

~~~mermaid
flowchart LR
    A[宿主 Agent] -->|生成与修订| W[架构定义]
    W -->|JSON · Python| R[Actrell Runtime]
    A <-->|CLI 或 MCP| R
    R --> S[(实例与证据)]
    S -->|回放检验| W
~~~

[系统架构](docs/architecture.md) · [更多案例](docs/examples.md) · [实测记录](docs/acceptance/ACTRELL_95_LAYOUT.md) · [完整文档](docs/README.md)
