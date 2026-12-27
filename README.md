<p align="center">
  <img alt="Actrell" src="./assets/logo.png" width="120">
</p>

<h1 align="center">Actrell</h1>

<p align="center"><strong>可编程的多智能体协作运行时</strong></p>

<p align="center">
  <a href="README.en.md">English</a> ·
  <a href="#设计哲学">设计哲学</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#黑箱实验">黑箱实验</a> ·
  <a href="docs/CHANGELOG.md">版本记录</a>
</p>

Actrell 让宿主 Agent 根据问题生成可执行的协作架构，调度多个子 Agent 共同求解，再用实际结果改进这套方法。

假设你要求两名成员独立验证一个结论。宿主负责派工，Actrell 负责执行这条约定。即使第一份答案看起来完全正确，第二份证据到齐之前，实验也无法结案。

## 设计哲学

**探索保持开放。** 架构规定结论需要哪些依据，模型自由选择推理路径和工具。

**协作保留分歧。** 每个成员都能留下自己的判断与证据。宿主可以追溯分歧从哪里开始，再决定如何验证。

**方法本身也是假设。** Agent 可以回放历史，检验规则变化，也可以用同一组数据重跑实验，比较两种方法的结果。

## 快速开始

准备 Python 3.10+ 和支持子 Agent 的 Codex CLI。从仓库根目录执行以下命令，把通用 Skill、协作架构和测试数据装进一个新项目。

~~~sh
mkdir -p ../actrell-demo/.agents/skills ../actrell-demo/.actrell/v9.5/architectures
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cp docs/examples/minimal-trigger.json ../actrell-demo/.actrell/v9.5/architectures/
cp docs/examples/tests.csv ../actrell-demo/
cd ../actrell-demo
codex
~~~

> 用项目里的黑箱实验架构分析 tests.csv。请派两个子 Agent，一个搜索，一个独立验证。让它们各自领取任务，用不同的身份提交证据。核对两份结果，给我全部最小花屏组合和复测方法。

## 黑箱实验

> 一个程序有 6 个开关。64 种设置都测过了，其中 34 种会花屏。请找出**所有**能稳定复现花屏的最小开关组合。

例如，同时打开第 2 和第 5 个开关，其他四个随便设都能复现花屏。少开其中任何一个，就有正常显示的情况。这是一条最小组合。

难点在“所有”。同一次花屏可能由几种不同的设置触发。即使每个故障样本都能解释，仍可能漏掉其他复现方法。

我们让 Codex 用一份[模拟测试数据](docs/examples/tests.csv)做了这个实验。它先生成协作架构，再并行派出两个子 Agent。

~~~mermaid
flowchart TD
    H[宿主 Agent] -->|派工| A[子 Agent A · 搜索]
    H -->|派工| B[子 Agent B · 独立验证]
    A -->|触发条件与复现样本| R[Actrell · 等待两份证据]
    B -->|独立结果与反例| R
    R -->|证据齐备| M[宿主核对差异并交付]
~~~

**A 搜索触发条件。** 它枚举开关的各种取值，逐条检查满足条件的配置是否全部花屏。

**B 从正常样本中找反例。** 它用 30 组正常配置排除不成立的猜想，再逐个去掉条件，检查每一个开关是否真的必要。

**宿主核对两份独立提交。** Actrell 在两人都提交后开放汇总，交付时直接引用两人的原始证据。每条结论都附有能复现花屏的设置，以及用来证明每个条件都必不可少的正常样本。

**两人都同意，答案就完整了吗？** 初版只问“必须打开哪些开关”，两人给出了相同的 4 条规则。可是第 1 号样本只开了第 6 个开关，依然花屏。为什么？

我们把每个开关的状态明确为“开、关、任意”，重新运行架构。两名成员都发现，**关掉第 3、4 个开关，同时打开第 6 个**，其他开关怎么设都会花屏。

| 同一宿主，每轮两名子 Agent | 找到的最小组合 | 解释的花屏样本 |
| --- | ---: | ---: |
| 初版架构 | 4 条 | 26 / 34 |
| 修订后的架构 | **8 条** | **34 / 34** |

[查看架构定义](docs/examples/minimal-trigger.json) · [核对 8 条组合和反例](docs/examples.md#双-agent-黑箱实验) · [对照实验记录](docs/acceptance/ACTRELL_95_LAYOUT.md#双-agent-对照)

[CLI 与 MCP](docs/getting-started.md) · [架构开发](actrell/skills/actrell-design/SKILL.md) · [多 Agent 协作](actrell/skills/actrell-multi-agent/SKILL.md) · [系统架构](docs/architecture.md) · [全部文档](docs/README.md)
