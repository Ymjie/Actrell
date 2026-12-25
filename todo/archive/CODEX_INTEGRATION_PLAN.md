# Actrell 在 Codex 中的协作方案

**让 Agent 用业务语言分工，让 Actrell 根据 Codex 的实际执行记录维护协作关系。** 主 Agent 说明要解决的问题、交给成员的材料和期望的结果。Codex 负责创建、运行和唤醒真实会话。Actrell 将这些会话关联到工作项，按授权提供任务，汇集回复和成果。直接上级决定采纳范围。

适配器把创建调用、真实线程、原话和已发布版本的对应关系保存在工作项里。会话中断、上下文压缩或更换主 Agent 后，都能从记录中接续。

## 一次协作在 Codex 中是什么样子

用户交给主 Agent 两份清单，要求核对一笔退款并交付重复订单表。主 Agent 选择两名成员并行处理。以下是目标交互示意。

> **主 Agent → 甲**　只读核对退款 R7 的两笔金额，回复判断和原始行号。材料选 `refunds@1`。
>
> **主 Agent → 乙**　从 `orders@1` 找出重复订单号，每个写一次，交付 `duplicates.csv`。

乙先完成。主 Agent 在当前工作项中看到以下内容。

| 委派 | 进度 | 结果与依据 | 可做的决定 |
| --- | --- | --- | --- |
| 退款核对 · 甲 | 处理中 | 已授权 `refunds@1` | 等待或补充问题 |
| 重复订单 · 乙 | 待采纳 | 重复订单号 41，共 1 行。`duplicates@1` 来源为 `orders@1` | 查看文件、采纳该版本或要求修订 |

主 Agent 打开文件核对后，采纳乙的 `duplicates@1`。随后甲回复“第 2 行为 10，第 3 行为 12，两笔金额冲突”。主 Agent 核对原件，将甲的文字判断作为依据，向用户交付判断和表格。两项任务各有自己的依据，完成顺序可以互换。

## 接入结构

- [x] 通用宿主接口记录创建调用及其结果，按直接上级权限校验绑定，支持中断后继续核对。[宿主观察测试](../../tests/test_host_observations.py)
- [x] 项目 Hooks、标记匹配、自动绑定与首轮上下文。已模拟早到事件、重复创建、两级委派和绑定前中断。[入口](../../hosts/codex/hooks.py) · [回归](../../tests/test_codex_hooks.py)
- [x] 逐轮收件、迟到追溯、接班和 App Server 事件关联。使用模拟事件覆盖两种创建协议和跨来源去重。[事件处理](../../hosts/codex/bridge.py)
- [x] 在独立临时项目用 DeepSeek 验证实际接单、逐轮收件和中断恢复。CLI V2 走成员主动接单路径，已绑定线程的首轮注入使用模拟事件验证。[实测记录](../../docs/CHANGELOG.md#codex-cli-真实协作验收)

沿用项目内的 Codex Skill、适配器和 Actrell CLI。在 `hosts/codex/` 内提供可按项目启停的 Hooks 配置和事件处理脚本。处理程序按事件启动，读取关联记录，调用内核已有的工作项操作，提交后退出。能读取当前线程事件的客户端还可以把 App Server 通知交给同一处理程序。持久状态统一保存在工作项中。

```mermaid
flowchart LR
    P[主 Agent] -->|分工与采纳| T[Actrell 工作项]
    P -->|原生派工与追问| C[Codex]
    C -->|创建与运行| S[SubAgent]
    C -->|工具回执与生命周期事件| A[Codex 适配器]
    A -->|登记真实会话和回复| T
    T -->|获准任务| A
    A -->|接单内容| S
    S -->|发布文件版本| T
    S -->|回复结论| C
    T -->|待核对的回复与成果| P
```

**Skill 负责入口。** 已将 Skill 收敛到脚本接入、Hooks 启停、原生调用和线程与会话回执映射。运行时 `context` 和能力文档提供当前动作与指引。架构决定角色、任务依赖和复核规则。

**适配器负责翻译。** 它将一次委派转成适合当前 Codex 客户端的原生调用，将创建、回复和停止回执转成 Actrell 可以核实的事实。Codex 具体工具名、字段差异、Hook 配置和事件处理脚本都归这个目录。[现有适配器](../../hosts/codex/adapter.py) · [Skill 入口](../../hosts/codex/SKILL.md)

**内核负责保存和校验协作记录。** 它保存委派、实际绑定、获准材料、回复、成果版本和上级决定。架构通过公开接口取得这些事实。每次发布或采纳都重新检查当前权限、版本和来源。[运行时总纲](AGENT_COLLABORATION_RUNTIME_PLAN.md) · [内核方案](KERNEL_REFACTOR_PLAN.md)

## 委派和真实会话的对应关系

**一次委派有两个来源的标识。** Actrell 为一次分工分配 `assignment_id`，记录任务、授权和直接上级。Codex 返回真实执行者的会话标识。连接两者的是本次原生创建调用。角色名称描述职责，即使甲乙都叫 `member`，也能分别认出它们。

主 Agent 提交分工时，内核先把委派和请求回执一起保存。适配器为本次创建分配唯一标记，生成 Codex 可直接使用的启动参数。标记只用于找到待绑定委派。启动消息中的业务材料由绑定后的接单步骤提供。

在当前 Skill 入口下，主 Agent 通过 Codex 原生工具执行一次 `spawn_agent`。若所在客户端允许适配器在同一父线程内直接发起创建，适配器可以在委派提交成功后代为调用。两种入口共用相同的绑定和收件过程。真实创建发生在内核事务之外。同一请求重试时，适配器先查原委派和实际创建结果。[委派准备与提交](../../cli/work_item.py)

适配器将创建过程中的三种信息连起来。

| 信息 | 从哪里取得 | 用途 |
| --- | --- | --- |
| 这次要派哪项工作 | 工作项、架构实例、直接上级、完整委派 ID、创建标记 | 限定本次可绑定的委派 |
| 谁实际发起了创建 | `PreToolUse` 中的父会话与 `tool_use_id`，以及同次调用的 `PostToolUse` 结果 | 验证创建来自该上级，关联真实返回值 |
| 子会话在哪里 | 创建回执与可用的 `item/completed` 事件 | 保存可用于消息和控制的会话标识，以及可用于识别成员的线程 ID |

关联唯一时，适配器代上级提交 `bind`，内核核实状态、上级关系和会话唯一性并记录来源。普通 Codex 子代理缺少对应委派，处理程序直接跳过。若只有一条缺少关联依据的启动事件，委派保留为待核实，`team` 给出缺失信息和补绑入口。[绑定规则](../../capabilities/delegation/sessions.py)

## 任务传递与启动时序

绑定成功后，内核为该成员生成一份任务说明。说明包含要回答的问题、允许使用的具体版本、写入范围、交付约定和当前可执行的动作。角色指南提供专业判断要求。可见的工具和操作随授权与任务状态变化。[成员接单与交付设计](SUBAGENT_DECOUPLING_PLAN.md)

`SubagentStart` 发生时，若 `agent_id` 已能定位到绑定记录，Hook 通过 `additionalContext` 把这份说明送入首轮。甲可以直接核对材料并回复，乙只在文件完成时提交一次版本。

启动事件也可能先于父会话回执到达。此时 Hook 立即返回，成员使用启动消息里的 `context --wait-bound 15` 取得同一份说明。绑定前只返回等待状态。材料授权、输入有效性或委派状态发生变化时，再提供变化内容。这个顺序同时适用于主会话派工和成员获准再派。

## 回复、成果与采纳

通用运行时已提供 `Host.member_context` 和 `Host.receive_reply`。适配器负责识别真实的发送者与轮次、送达任务及调用收件接口。直接上级用 `handoff --reply-id` 选择该轮原话和实际版本。[宿主接口](../../docs/reference/runtime.md)

Actrell 分别记录**成员说了什么、实际发布了什么、上级采用了什么**。三份记录可以在不同时间到达。

以乙为例，`publish` 先生成 `duplicates@1`，记录作者、文件摘要和 `orders@1` 来源。Codex 返回乙的答复后，适配器用已绑定线程和本轮标识归属回复，核对答复中引用的版本。若乙报告“已生成文件”却缺少发布回执，上级会看到待补充版本的提示，仍可以追问乙。

`SubagentStop` 和可用的 `turn/completed` 事件共同提供收件线索。同一轮的重复通知合并，后续追问产生新一轮记录。空消息、中断或等待结束仅更新运行情况。收到完整回复后，上级选择结论、依据和具体版本，适配器补齐委派与发送者，内核通过 `handoff` 登记。文字判断关联原回复和授权输入，文件交付关联明确采纳的版本。[成果登记](../../capabilities/provenance/registration.py) · [交接校验](../../capabilities/delegation/sessions.py)

## 中断与接班

工作项是接班入口。`SessionStart` 发现明确关联时恢复当前工作摘要，涉及多个候选工作项时由主 Agent 选择。`Interrupt` 和 `SessionEnd` 可以提供根会话退出线索。`resume` 将工作项记录与实际会话清单对照，返回需要继续做的事情。[接班入口](../../docs/reference/cli.md#委派与接单)

例如主会话在乙创建后立即中断。新会话按原创建记录找到乙，补齐绑定并继续接单。若乙已经回复，接班者直接看到待采纳的 `duplicates@1`。若创建结果仍然未知，保留待核实记录，确认原会话缺失后再重派。已关闭委派的真实会话另行跟踪到回收完成，迟到回复只供追溯。

## Codex 支持范围与验证依据

按实际入口启用每项能力。能取得可信创建回执就自动绑定，能在首轮定位成员就自动注入，能取得实际回复就自动收件。其余步骤沿用现有 CLI。这样，同一工作项可以在启用 Hooks 的会话中开始，也能由仅有 CLI 的会话接续。

本机 Codex CLI 0.172.0 已启用 Hooks 功能。真实验证按用户指定的独立 CLI 测试项目执行。下列字段来自协议与对应版本源码。

| 入口 | 用于确认关联的字段 |
| --- | --- |
| 原生创建 V1 | 创建返回 `agent_id`。可用时用 `collabAgentToolCall` 的 `senderThreadId`、`receiverThreadIds` 交叉核对。[V1 创建](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/tools/handlers/multi_agents/spawn.rs#L191) |
| 原生创建 V2 | 创建返回 `task_name`。用 `subAgentActivity` 的 `agentPath` 与 `agentThreadId` 连接控制路径和线程。本次 CLI 回执含完整路径。没有活动通知时，用成员接单命令与 Hook 线程关联。[V2 创建](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/tools/handlers/multi_agents_v2/spawn.rs#L155) |
| 生命周期 Hooks | `SubagentStart` 给出子线程标识，`SubagentStop` 可带最后消息。根会话的退出线索与子会话的完成回执分别处理。[事件分发](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/hook_runtime.rs#L133) · [Hook 字段](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/hooks/src/schema.rs#L279) |

**CLI 复测步骤**　用开头的两份材料，在独立 CLI 项目让乙先回复，并在创建后、绑定前中断一次。检查实际创建总数为二，甲乙各自只得到自己的材料，回复和版本归属准确，接班能继续原来的工作。记录模型执行的操作。原生派工次数、自动绑定和首轮注入分别计量。[开发守则](../../AGENTS.md) · [成员回归](../../tests/test_work_items.py)
