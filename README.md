# Actrell 9.0.0

Actrell 让模型在项目里保存委托、接续工作、共享进展和交付成果。用户提出目标和验收条件，宿主模型自主调查、调用工具、试验、创作、分工和改道。回执中的 actions 列出此刻可以提交给所选架构的业务变化。

具体架构定义业务状态、计算、判断依据和交付条件。内核负责快照、事务、版本、幂等、恢复、视图与封存。随包共享黑板和外部架构使用同一份[开发契约](actrell/references/authoring.md)。移除随包架构目录也能独立安装和运行外部架构。

## 安装

准备 Python 3.10+，把 actrell.tar.gz 解压到任意新目录。CLI 和 Python 接口只需标准库。下面从业务项目根目录执行，先取启动表单。

~~~sh
mkdir -p "$HOME/tools"
tar -xzf /归档路径/actrell.tar.gz -C "$HOME/tools"
python3 -B "$HOME/tools/actrell/__main__.py" --project "$PWD" start --json '{}'
~~~

在 POSIX Shell 中也可以直接执行安装目录的 run。把[通用 Skill](actrell/SKILL.md)交给宿主读取即可开始。按需使用[设计](actrell/skills/actrell-design/SKILL.md)、[编译](actrell/skills/actrell-compile/SKILL.md)、[架构开发](actrell/skills/actrell-develop/SKILL.md)和[多 Agent 协作](actrell/skills/actrell-multi-agent/SKILL.md)。升级时使用全新安装目录。

**MCP 是可选入口。** 由部署者安装 SDK 2.x 并注册本地 stdio 服务。已接通且绑定当前项目时，宿主优先使用现成工具。缺少 SDK、连接失败或绑定不明时可直接用 CLI 或嵌入的 Python 接续。编译、授权和选版通过 CLI 或 Python 办理。[安装、注册与故障处理](actrell/references/tools.md) · [切换入口与恢复](actrell/references/recovery.md)

### 可选的 Skill 发现示例

支持 ~/.agents/skills 和符号链接的宿主可按下例注册五份 Skill。下文的 $actrell 表示按宿主约定点名，也可以直接指定通用 Skill 文件。

~~~sh
mkdir -p ~/.agents/skills
ln -s "$HOME/tools/actrell" ~/.agents/skills/actrell
for skill in actrell-design actrell-compile actrell-develop actrell-multi-agent; do
  ln -s "actrell/skills/$skill" ~/.agents/skills/"$skill"
done
~~~

## 使用

直接向宿主提出委托，例如“$actrell 根据这两版运行报告核实升级后的资源消耗”。空项目使用唯一随包的[通用黑板双图](actrell/architectures/blackboard/ARCHITECTURE.md)。规划本身也是业务。模型根据目标、材料和时限判断追查什么、怎样分工、何时改道。黑板记录这些决定，计算证据与依赖变化的影响，按价值和影响调整建议顺序。质疑触发复核，必要问题决定能否正式交付。

简单委托可以在启动后直接交付。比如修改代码、复跑测试后提交修复结果、文件路径和验证记录。需要跟进时，一次进展可包含多条发现、修订、判断和后续问题。黑板区分原文明示与推导。一条已核实的材料就能支持计算，也可以引用当前有效的结论继续推导。

宿主也可在项目 .actrell/config.json 中设置 {"architecture":"user/editor"}。例如将以下原文存入 ~/.actrell/architectures/editor/ARCHITECTURE.md。

> 根据读者需求修改稿件，保留原始事实，并说明重要改动。

只需模型判断时，宿主自动编译、核对并选用轻量定义。需要强制顺序时，宿主生成 flow 声明。需要业务计算时，宿主生成架构程序，外部代码经版本授权后试跑。核对候选后可跨项目复用。[编译、比较和选版](actrell/references/compilation.md)

新架构先试跑并反推实际行为，核对通过后用于正式委托。程序和流程候选需要记录业务可用性与运行成本，至少有一次试跑完全通过日常操作完成。外部 Python 按内容版本授权。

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

黑板允许先调查、先提出假设、同时追查不同方向，或在交付前继续质疑。模型可选择“提交进展”合并处理发现和判断，也可单独改变调查方向。正式判断只使用已核实的证据。记录中可分别保留初步回答、核实条件、优先级、选择理由与状态。

例如外部答复尚未到齐时，先给出成立条件和阶段建议。原实例保留未解决的问题。收到补充材料后，黑板跟踪哪些成果需要重新核实。用 read 的 ref=stages 查历次阶段成果，ref=board 查问题与依赖。用户要求和质疑复核须解决。自行增加的必要方向可说明理由，先处理仍依赖它的事项，再调整必要性。已失效的主结论须重新核实。

### 顺着新线索追问

在同一项目中直接追问，宿主可查找相符的实例。也可以明确给出上次的实例号。例如，查付费人数下降时发现统计口径变了，可以这样接着问。

> $actrell 接续实例 ID，上周开始退款订单不再计入付费人数，把前后两周按同一口径重算后，原先关于用户流失的判断还有哪些站得住？

### 多 Agent 运行实例

> $actrell 核实今天能否赶上植物园末班接驳车。让一名成员核对离场记录并直接登记，另一名独立核对时刻表后回传。请根据实际材料汇总，结案时告诉我还有多少余量。

这次实测用同一个 File 实例。协调者把共同目标写进启动实参，分别向两位成员发送材料。甲核对闸机日志和步行时间。乙在独立会话里比较旧站牌和本周通知。协调者核对双方回传后提交判断。

| 材料 | 核对结果 |
| --- | --- |
| 甲拿到 17:08 离馆的闸机日志，闸机到南门步行 4 分钟 | 预计 17:12 到南门 |
| 协调者掌握南门到车站步行 7 分钟 | 预计 17:19 到站 |
| 乙看到工作日旧站牌 17:18、本周工作日改为 17:23、提前两分钟停检 | 当前适用的停检时间为 17:21 |

**按给定步行时间，能赶上，检票余量两分钟。** 协调者核对最终回执中的 delivery。若成员在核对期间又修改了材料，旧视图封存会被拒绝。此时应重新读取、核实受影响的计算，再决定是否交付。[完整实测与成本](todo/ACTRELL_9.md)

#### 运行图

~~~mermaid
sequenceDiagram
    participant C as 协调者
    participant A as 甲
    participant B as 乙
    participant I as 实例
    C->>I: 保存共同目标
    par 离场时间
        C->>A: 分配闸机记录
        A->>I: 读取并用本人视图登记
        A-->>C: 版本与材料引用
    and 末班时刻
        C->>B: 分配站牌和通知
        B-->>C: 适用班次和停检时间
    end
    C->>I: 核对当前材料并提交汇总
    C->>I: 用当前视图封存
    I-->>C: completed 和 delivery
~~~

#### 数据流向图

~~~mermaid
flowchart LR
    A[离馆 17:08] -->|步行 4 分钟| B[南门 17:12]
    B -->|步行 7 分钟| C[到站 17:19]
    D[本周通知 17:23] -->|提前 2 分钟| E[停检 17:21]
    C --> F[余量 2 分钟]
    E --> F
~~~

#### 架构图

~~~mermaid
flowchart TD
    U[用户目标与授权] --> H[宿主模型]
    S[五份 Skill 和公开手册] --> H
    H --> T[调查工具与子 Agent]
    T --> H
    H <-->|CLI · Python · MCP| K[Actrell 内核]
    K --> P[项目实例、事务、视图和恢复]
    K <-->|标准扩展契约| A[当前架构快照]
    B[随包共享黑板] -.按项目选择.-> A
    X[外部架构] -.按项目选择.-> A
~~~

成员分工、资料隔离和复核独立性由宿主落实。共享写入使用同一项目、同一实例和各自读取的视图。成员退出时，接手人先查已提交记录，再处理尚未写入的发现。[多 Agent Skill](actrell/skills/actrell-multi-agent/SKILL.md)

## 项目生命周期

1. 架构放在个人库，项目在 .actrell/config.json 中选择架构。新实例保存当时的定义、原文、代码和资料快照。
2. 用 start 创建实例，在两次提交之间自行选择工作方法。回执中的 phase 表示声明流程的当前状态。实例可以持续办理多次委托，在各业务操作中提交阶段成果。
3. 切换会话后用 read {} 按委托摘要、修订和完成状态找到实例，再按编号接续。通过 ref=events 查看阶段变化及成果。修改架构或项目绑定只影响新实例。
4. 由架构决定何时允许 finish。主 Agent 确认整个实例结束后封存，正式回执 completed=true，之后可读取最终交付与历史记录。

## 运行接口

| 工具 | CLI 同形调用 | 用途 |
| --- | --- | --- |
| actrell_start | RUN start --json '{}' | 获取启动表单，补齐 inputs 后创建实例 |
| actrell_read | RUN read --json '{"instance_id":"ID"}' | 接续，按 ref 查局部，按 since 查增量 |
| actrell_act | RUN act --json '{"instance_id":"ID","view_id":"视图号","request_id":"本次请求的唯一编号","action":"操作名","values":{}}' | 按该操作的 fields 填实际值 |

RUN 指安装目录的 run 或 `python3 /安装目录/actrell/__main__.py`。actions 按操作汇集字段和可选的判断原则。大项可按 ref 或 context_ref 展开。CLI、Python、MCP 和展开的静态工具都由调用者显式传本人所见的 view_id。智能操作按相关依据核实，finish 需要包含该操作的当前修订视图，并在事务中复核业务条件。连续操作可返回变化项，传 full=true 或重新 read 可取全量视图。预演在参数中加 "check":true。带 request_id 的 act 可按原参数重放。长材料由宿主保存并核对版本，实例可持有项目相对路径。

[通用 Skill](actrell/SKILL.md) · [多 Agent Skill](actrell/skills/actrell-multi-agent/SKILL.md) · [CLI](actrell/references/cli.md) · [Python 和 MCP](actrell/references/tools.md) · [恢复](actrell/references/recovery.md)

## 架构作者

用 RUN architectures 列出架构，`RUN start --json '{"name":"库名/名称"}'` 查原文、表单和授权状态。内置黑板由架构自行管理 SQLite，测试用的投票与调研包位于 tests/fixtures/。

[架构包](actrell/references/authoring.md)可以提供 initialize、observe、act、evaluate 和独立的 maintenance。精确编辑使用 RUN maintain 或 Python 的 maintain，保留版本检查、预演、重放和审计。架构根据事实决定提供什么操作，宿主可自由选择合法方向。内核负责实例隔离、版本、请求幂等、并发和封存。通用记录默认开放。需要专有业务规则时可关闭通用记录。分工、复核和审批等业务规则由各架构定义。

## 存储和版本

- ACTRELL_HOME 默认为 ~/.actrell。个人库在 architectures/。config.json 可配置其他库，例如 {"libraries":{"company":"/path/to/library"}}。同名时用 company/名称。
- 项目 .actrell/config.json 支持 {"storage":{"backend":"auto","path":".actrell/v9/instances","timeout_ms":5000}}。auto 沿用已有后端，新路径在支持锁与原子替换的 POSIX 环境优先用 file。也可指定 sqlite。
- 架构自有数据位于项目 .actrell/v9/data/实例号/。试跑使用独立的用户目录。架构可自行创建数据库，和内核后端自由组合。迁移时一并备份实例及其数据目录。
- Python 代码在宿主进程运行。外部架构按名称和内容版本授权。修改原文、代码或资料后重新授权。已启动实例使用原快照。9.0 使用独立持久化契约，个人目录下 definitions、trials、trust 按 9.0 分区。旧数据保留在原位置，用对应旧包查阅。自定义存储路径也应为新版选择独立位置。

## 开发与发布

~~~sh
python3 -B -m tools.render_references
python3 -B -m unittest
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
~~~

[版本说明](docs/CHANGELOG.md) · [9.0 独立安装与宿主验收](todo/ACTRELL_9.md) · [架构开发](actrell/references/authoring.md) · [字段规格](actrell/references/contracts.md)
