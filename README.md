# Actrell 8.2

Actrell 运行用户定义的工作架构。从构想出发，宿主 Agent 先用场景预演确定 ARCHITECTURE.md。编译时把模型判断绑定到业务操作，用声明和 Python 处理确定的规则与计算。宿主根据回执自主调查、提出新方向和提交判断，Actrell 保存进展并核实当前依据。

架构原文、规则和判断原则表达业务含义。架构程序依赖[开发契约](actrell/references/authoring.md)，提供业务状态、操作、字段和判断依据。Actrell 将这些内容转换成宿主可用的问题、表单和拒绝反馈，统一处理命令、版本绑定和按需展开。

## 安装

准备 Python 3.10+，从归档目录执行以下命令。以支持 ~/.agents/skills 的宿主为例。

~~~sh
mkdir -p ~/.agents/skills
tar -xzf actrell.tar.gz -C ~/.agents/skills
for skill in actrell-design actrell-compile actrell-develop actrell-multi-agent; do
  ln -s "actrell/skills/$skill" ~/.agents/skills/"$skill"
done
~/.agents/skills/actrell/run start --json '{}'
~~~

日常委托使用 $actrell。按需调用[设计](actrell/skills/actrell-design/SKILL.md)、[编译](actrell/skills/actrell-compile/SKILL.md)、[架构开发](actrell/skills/actrell-develop/SKILL.md)和[多 Agent 协作](actrell/skills/actrell-multi-agent/SKILL.md)。同级链接允许独立点名。升级时使用全新安装目录。可以直接用 python3 /安装路径/actrell/__main__.py 运行。

## 使用

直接向宿主提出委托，例如“$actrell 根据这两版运行报告核实升级后的资源消耗”。空项目使用唯一随包的[通用黑板双图](actrell/architectures/blackboard/ARCHITECTURE.md)。规划本身也是业务。模型根据目标、材料和时限判断追查什么、怎样分工、何时改道。黑板记录这些决定，计算证据与依赖变化的影响，按价值和影响调整建议顺序。质疑触发复核，必要问题决定能否正式交付。

一次进展可包含多条发现、修订、判断和后续问题。黑板自动维护证据关系，逐项保存来源，按名称或短引用核对材料版本。原始记录明示的答案可直接引用，比较、计算和因果判断须有多步依据。

宿主也可在项目 .actrell/config.json 中设置 {"architecture":"user/editor"}。例如将以下原文存入 ~/.actrell/architectures/editor/ARCHITECTURE.md。

> 根据读者需求修改稿件，保留原始事实，并说明重要改动。

只需模型判断时，宿主自动编译、核对并选用轻量定义。需要强制顺序时，宿主生成 flow 声明。需要业务计算时，宿主生成架构程序，外部代码经版本授权后试跑。核对候选后可跨项目复用。[编译、比较和选版](actrell/references/compilation.md)

新架构先试跑并反推实际行为，核对通过后用于正式委托。程序和流程候选需要记录业务可用性与运行成本，至少有一次试跑完全通过日常操作完成。8.0、8.1 已有实例按快照接续。外部 Python 仍须按内容版本授权。

## 最佳实践

[一句话委托](#用一句话提出复杂问题) · [多 Agent 运行实例](#多-agent-运行实例) · [运行图](#运行图) · [数据流向图](#数据流向图) · [架构图](#架构图)

### 用一句话提出复杂问题

说清你要做的决定，带上手头的材料和最难取舍的条件，给 Actrell 留出探索空间。下面每条都可以单独发给宿主。

**排查原因**

- $actrell 最近两周注册量涨了三成，付费人数却少了，结合投放、埋点和订单记录，帮我查清原因，先保留实例等我核对数据。
- $actrell 这个项目在本地一直能跑，到了 CI 偶尔超时，帮我从失败日志和最近的提交里找出触发条件，修好并验证。
- $actrell 我们每个迭代都在加班，交付却越来越慢，翻一下近三个月的需求变更、工单和代码评审记录，看看先改哪个环节最管用。

**探索方案**

- $actrell 我想把这个内部工具做成收费产品，从现有用法和同类产品的差评里找找，哪类人最可能为哪个功能付钱？
- $actrell 团队只有两个人，六周后要让第一批客户用起来，看看现有代码和客户访谈，第一版砍掉哪些功能还能解决他们最头疼的问题？
- $actrell 这套老系统要逐步迁到新平台，月底还得照常结账，帮我找出最适合先迁的一块，想清楚出了问题怎么切回来。

**做取舍**

- $actrell 这三家供应商的报价口径都不一样，按我们过去一年的实际用量算算，业务量翻倍后哪家最划算？
- $actrell 对照我的简历、两份录用通知和岗位描述，假如两年后想转做技术负责人，我该选哪份工作，还有什么值得在签约前问清楚？
- $actrell 结合这几套房源、我俩的通勤路线和孩子的接送时间，帮我挑出最值得周末实地看的两套房。

**找反例和遗漏**

- $actrell 假设这次上线后最重要的客户当天就要求回滚，对照发布方案、客户配置和历史故障，最可能是哪里出了问题？
- $actrell 这份调研报告认为降价能提高总收入，回到原始问卷和订单明细里找找，哪些证据最可能推翻这个结论？
- $actrell 假设明天有位新同事独自接手这个项目，请从搭环境到发布第一个版本逐步核对，把他可能卡住的地方写进 README。

### 根据发现改变方向

回执的 actions 描述当前值得判断的问题。黑板允许先调查、先提出假设、同时追查不同方向，或在交付前继续质疑。模型可选择“提交进展”合并处理发现和判断，也可单独改变调查方向。正式判断只使用已核实的证据。记录中可分别保留初步回答、核实条件、优先级、选择理由与状态。

例如外部答复尚未到齐时，先给出成立条件和阶段建议。原实例保留未解决的问题。收到补充材料后，黑板跟踪哪些成果需要重新核实。用 read 的 ref=stages 查历次阶段成果，ref=board 查问题与依赖。只有正式封存才结束办理。

### 顺着新线索追问

在同一项目中直接追问，宿主可查找相符的实例。也可以明确给出上次的实例号。例如，查付费人数下降时发现统计口径变了，可以这样接着问。

> $actrell 接续实例 ID，上周开始退款订单不再计入付费人数，把前后两周按同一口径重算后，原先关于用户流失的判断还有哪些站得住？

### 多 Agent 运行实例

以下是 8.1 的历史演练。8.2 新实例通过业务提交维护双图，精确编辑使用独立的开发维护入口。

> $actrell 从 https://example.org/ 出发，核对云册 2.1 付费版能否通过官方 Python SDK 正式使用创建文档、批量导出和历史版本恢复，给出最低 SDK 版本。

用户只给一个入口，协调者按需要核实的问题分工。**云册、网址和三份资料均为示例**。本次演练由协调者直接分发模拟摘录，三个子 Agent 独立判断，协调者通过安装包的 `run` 登记回传结果。下面的任务号、修订号和交付回执来自实际运行。

| 子 Agent | 独立核对的资料 | 回传给协调者的判断 |
| --- | --- | --- |
| 文档成员 | 《云册 v2 公开手册》 | 创建和批量导出已正式发布，恢复仍限受邀预览。按手册判断，迁移条件尚未满足。 |
| 发布成员 | 《云册 2.1 发布公告》 | 从 2.1 起，全部付费账户均可正式使用恢复功能，免费账户仍需邀请。 |
| SDK 成员 | 《云册 Python SDK 更新日志》 | 1.8 已支持创建和批量导出，1.9 首次支持恢复。服务端是否开放还要查公告。 |

#### 运行图

~~~mermaid
sequenceDiagram
    participant M as 协调者
    participant D as 文档成员
    participant P as 发布成员
    participant S as SDK 成员
    participant B as Actrell 黑板
    M->>B: start 登记主任务 root
    par 核对功能状态
        M->>D: 三项都正式发布了吗？
        D-->>M: 恢复仍需邀请
    and 核对版本和账户
        M->>P: 2.1 有哪些开放范围变更？
        P-->>M: 付费账户已开放恢复
    and 核对客户端
        M->>S: 哪个版本首次集齐三项？
        S-->>M: Python SDK 1.9
    end
    M->>B: 登记事实、判断和质疑关系
    B-->>M: 自动生成 review-15
    M->>D: 带回公告，复核原判断的适用范围
    D-->>M: 2.1 付费账户满足条件
    M->>B: resolve 复核问题，再回答 root
    M->>B: finish 提交已核实结论
    B-->>M: completed=true
~~~

#### 数据流向图

~~~mermaid
flowchart TD
    subgraph F[事实图]
        A[手册：恢复受邀预览] ---|同一功能的开放范围| B[公告：2.1 付费版正式开放]
        B ---|服务端与客户端条件| C[更新日志：1.9 首次支持恢复]
    end
    subgraph R[判断图]
        E[付费版三项已开放] -->|质疑| D[恢复仍需邀请]
        E -->|支持| G[可迁移，最低 SDK 1.9]
        H[客户端至少需要 1.9] -->|支持| G
    end
    A -->|预览限制| D
    A -->|另两项已发布| E
    B -->|版本和账户范围| E
    C -->|首次支持版本| H
    D -.->|复核适用范围| Q[review-15]
    Q -->|已核实| T[封存交付]
    G -->|回答 root| T
~~~

**分歧如何解决？** 协调者把公告交回最初判定“仍需邀请”的文档成员。该成员确认，公告明确覆盖本次指定的版本和账户类型。若换成免费账户，即使 SDK 已升级到 1.9，也要另行核实邀请资格。

| 修订 | 实际操作与回执 |
| --- | --- |
| 1–6 | `start` 创建 `root`，三次 `fact` 记录各自出处，两次 `relate` 关联事实。 |
| 7–14 | 四次 `reason` 记录判断和候选结论，四次 `link` 写明依据。手册同时提供了两项正式功能和一项预览限制。 |
| 15–17 | 用 `relate` 登记一条质疑和两条支持关系。`read` 查询 `conclusions` 已能看到 `reason/decision`，此时 `pending` 仍列出 `root` 和 `review-15`。 |
| 18–19 | 首次 `resolve` 把 `basis` 填成数组，收到 `field.type`。按回执改用字符串 `"reason/paid"` 回答复核问题，再以 `"reason/decision"` 回答主任务。 |
| 20 | 查 `confirmed` 后按 `finish` 表单把 `basis` 填为引用数组。File 与 SQLite 封存后均读回以下结果。 |

正式回执节选：

~~~json
{
  "revision": 20,
  "completed": true,
  "delivery": {
    "result": "云册 2.1 付费版可正式使用三项功能，官方 Python SDK 最低 1.9。",
    "basis": ["reason/decision"]
  }
}
~~~

#### 架构图

~~~mermaid
flowchart TB
    U[用户] <-->|委托与交付| M
    subgraph Host[宿主]
        M[主 Agent · 协调者] <-->|分派问题与回传依据| W[文档、发布、SDK 子 Agent]
        K[通用 Skill 与多 Agent Skill] -.->|操作与协作指引| M
    end
    M <-->|start / read / act| I[CLI 或原生工具]
    subgraph Actrell[Actrell 运行时]
        I <--> N[内核 · 实例、版本、幂等与封存]
        N <-->|调用架构并取得可用操作| B[黑板架构 · Planner 与双图核实]
    end
    N <--> P[(实例存储 · File 或 SQLite)]
    B <--> DB[(黑板自有 SQLite)]
~~~

本例由协调者统一写入实例。需要让成员持续跟进时，可按[多 Agent Skill](actrell/skills/actrell-multi-agent/SKILL.md)共享实例号，约定各自负责的任务和写入范围。黑板的复核触发条件见[架构原文](actrell/architectures/blackboard/ARCHITECTURE.md)。

## 项目生命周期

1. 架构放在个人库，项目在 .actrell/config.json 中选择架构。新实例保存当时的定义、原文、代码和资料快照。
2. 用 start 创建实例，按 actions 执行业务操作。回执中的 phase 表示声明流程的当前状态。实例可以持续办理多次委托，在各业务操作中提交阶段成果。
3. 切换会话后用 read 和实例号接续。通过 ref=events 查看阶段变化及成果。修改架构或项目绑定只影响新实例。
4. 由架构决定何时允许 finish。主 Agent 确认整个实例结束后封存，正式回执 completed=true，之后可读取最终交付与历史记录。

## 运行接口

| 工具 | CLI 同形调用 | 用途 |
| --- | --- | --- |
| actrell_start | RUN start --json '{}' | 获取启动表单，补齐 inputs 后创建实例 |
| actrell_read | RUN read --json '{"instance_id":"ID"}' | 接续，按 ref 查局部，按 since 查增量 |
| actrell_act | RUN act --json '{"instance_id":"ID","view_id":"视图号","action":"操作名","values":{}}' | 按该操作的 fields 填实际值 |

RUN 指安装目录的 run。actions 按操作汇集字段和可选的判断原则。大项可按 ref 或 context_ref 展开。CLI 和 Python 提交时携带作出判断时的 view_id，MCP 按连接和实例托管。连续操作可返回变化项，传 full=true 或重新 read 可取全量视图。预演在参数中加 "check":true。带 request_id 的相同操作可重放。长材料由宿主保存并核对版本，实例可持有项目相对路径。

[通用 Skill](actrell/SKILL.md) · [多 Agent Skill](actrell/skills/actrell-multi-agent/SKILL.md) · [CLI](actrell/references/cli.md) · [Python 和 MCP](actrell/references/tools.md) · [恢复](actrell/references/recovery.md)

## 架构作者

用 RUN architectures 列出架构，`RUN start --json '{"name":"库名/名称"}'` 查原文、表单和授权状态。内置黑板由架构自行管理 SQLite，测试用的投票与调研包位于 tests/fixtures/。

[架构包](actrell/references/authoring.md)可以提供 initialize、observe、act、evaluate 和独立的 maintenance。精确编辑使用 RUN maintain 或 Python 的 maintain，保留版本检查、预演、重放和审计。架构根据事实决定提供什么操作，宿主可自由选择合法方向。内核负责实例隔离、版本、请求幂等、并发和封存。通用记录默认开放。需要专有业务规则时可关闭通用记录。分工、复核和审批等业务规则由各架构定义。

## 存储和版本

- ACTRELL_HOME 默认为 ~/.actrell。个人库在 architectures/。config.json 可配置其他库，例如 {"libraries":{"company":"/path/to/library"}}。同名时用 company/名称。
- 项目 .actrell/config.json 支持 {"storage":{"backend":"auto","path":".actrell/v8/instances","timeout_ms":5000}}。auto 沿用已有后端，新路径在支持锁与原子替换的 POSIX 环境优先用 file。也可指定 sqlite。
- 架构自有数据位于项目 .actrell/v8/data/实例号/。试跑使用独立的用户目录。架构可自行创建数据库，和内核后端自由组合。迁移时一并备份实例及其数据目录。
- Python 代码在宿主进程运行。外部架构按名称和内容版本授权。修改原文、代码或资料后重新授权。已启动实例使用原快照。恢复旧版随包实例时一并保留 ACTRELL_HOME 中的版本授权。8.2 沿用 8.0 持久化契约和存储目录。

## 开发与发布

~~~sh
python3 -B -m tools.render_references
python3 -B -m unittest
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
~~~

[版本说明](docs/CHANGELOG.md) · [8.2 独立安装与宿主验收](todo/ACTRELL_82.md) · [架构开发](actrell/references/authoring.md) · [字段规格](actrell/references/contracts.md)
