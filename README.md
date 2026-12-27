# Actrell 9.5.0

Actrell 让宿主 Agent 根据手头的任务生成一套可运行的工作架构。用户直接说要解决什么问题。宿主判断是否值得建档、哪些工作需要接续、哪些条件需要程序强制检查，也可以复用项目里已有的方法。

**纯 JSON 架构和带 Python 扩展的架构都由宿主大模型推进。** 宿主读当前回执，调查材料、选择操作并提交结果。Actrell 校验这一步，保存架构快照和业务进度，返回下一组可用操作。换一个会话也能接手。

例如审稿时，JSON 的 `flow` 规定待审时可以退回或核准，`intelligence` 要求核实稿件里的结论是否有依据。宿主读稿后决定走哪条分支。即使只写 `goal`，宿主也要判断还缺什么、何时可以交付。需要按当前数据生成操作、提取相关材料或复算业务条件时，再加 Python 扩展。[智能行为](actrell/references/authoring.md#智能行为) · [审稿声明](actrell/references/compilation.md#声明)

生成、修订或编译时按需查[架构设计](actrell/skills/actrell-design/SKILL.md)。也可通过 `RUN read --json '{"ref":"authoring"}'` 取得同一份说明和项目目录。宿主逐项对照声明、模型判断、流程、协作、交付、程序扩展和验证方式，按业务需要选择组合。

## 点名架构，接续实例

**架构是可复用的工作方法，实例是这个方法处理的一件具体业务。** 用户可以直接点名已有架构，也可以让宿主自己判断。

- “用称重架构处理下一批，包装重 50 克。” 宿主用 `read {"name":"称重","ref":"architecture"}` 取表单，再带本批实参新建实例。短名跨库重名时，用 `project/称重` 等完整名称指定。
- “接着办昨天那批，刚称出来 260 克。” 宿主按实例号或委托摘要找回原记录，继续用昨天那批的皮重。
- “先把称重做成项目架构，等下一批到货再用。” 宿主写好项目架构文件，按名检查，取得启动表单。此时实例数为零。以后可用 `read {"name":"称重"}` 查各批正式实例。

## 从一句委托到交付

> 每次先称重，再给出净重。这批包装重 35 克。

宿主把“先称重”写成只有两个状态的项目架构。下面是从独立安装包运行的三次 CLI 调用和回执节选。RUN 代表安装目录的 actrell/run。复跑时将视图号换成自己刚收到的值。

**写一次架构文件**。宿主将以下内容保存为 `.actrell/v9.5/architectures/称重.json`。

~~~json
{
  "goal": "称重后给出净重",
  "records": false,
  "inputs": {"皮重克": {"type": "number"}},
  "flow": {"initial": "待称", "states": {
    "待称": {"actions": {"称重": {"fields": {"毛重克": {"type": "number"}}, "to": "已称"}}},
    "已称": {"can_finish": true}
  }}
}
~~~

**实例化**。本次调用提供实际的皮重。

~~~sh
RUN start --json '{"name":"称重","inputs":{"皮重克":35}}'
~~~

~~~json
{"accepted":true,"instance_id":"i-5f45efd6f133488f8a3e6139b3681905","revision":1,"phase":"待称","actions":{"称重":{"fields":{"毛重克":"number"}}},"view_id":"iX0Xv1vEzSI-KPmE5s2gZBYf0OjniDQILataapDcU996f824faa"}
~~~

**登记读数**。秤显示 260 克，宿主照着当前操作填入数值。

~~~sh
RUN act --json '{"view_id":"iX0Xv1vEzSI-KPmE5s2gZBYf0OjniDQILataapDcU996f824faa","action":"称重","values":{"毛重克":260}}'
~~~

~~~json
{"accepted":true,"revision":2,"phase":"已称","actions":{"finish":{"fields":{"result":"value"}}},"mode":"delta","view_id":"iX0Xv1vEzSI-KPmE5s2gZBa_KxyAuhF1yYaHgul3ccfb47ff006"}
~~~

**提交结果**。宿主算出 260 − 35 = 225 克，用最新视图封存。

~~~sh
RUN act --json '{"view_id":"iX0Xv1vEzSI-KPmE5s2gZBa_KxyAuhF1yYaHgul3ccfb47ff006","action":"finish","values":{"result":"净重 225 克"}}'
~~~

~~~json
{"revision":3,"completed":true,"delivery":{"result":"净重 225 克"}}
~~~

下批只需传 `{"name":"project/称重","inputs":{"皮重克":50}}`。工作方法保存在项目 `.actrell/v9.5/architectures/称重.json`，每批有独立实例。需要程序复算净重时，宿主可按[架构开发契约](actrell/references/authoring.md)编写 Python 扩展。

## 在工作方法里约定交付和协作

例如宿主要把批次号和最后一次实测毛重原样带入交付，同时要求操作员先领取称重任务。将下面的文件保存为 `.actrell/v9.5/architectures/入库实测.json`。

~~~json
{
  "goal":"核对批次和实测毛重",
  "records":false,
  "inputs":{"批次":{"type":"string"}},
  "flow":{"initial":"待称","states":{
    "待称":{"actions":{"称重":{"fields":{"克":{"type":"integer","minimum":0}},"to":"已称"}}},
    "已称":{"can_finish":true}
  }},
  "participation":[{"actions":["称重"],"task":"实测","level":"local"}],
  "finish":{"批次":{"from":{"input":"批次"}},"毛重克":{"from":{"action":"称重","field":"克"}}}
}
~~~

~~~sh
RUN read --json '{"name":"入库实测","ref":"architecture"}'
RUN start --json '{"name":"入库实测","inputs":{"批次":"N13"}}'
~~~

操作员依次选择“领取实测”“称重”“finish”。只有称重需要填写克数。封存时核对 sources，fields 为空即可省去 values。接入工具在首次办理时建立本地身份，自动签名。需要强制异人复核时，由部署方注册受信签发方，架构声明 verified 和 different_from。宿主负责会话、密钥和资料隔离。[参与者与交接](actrell/references/participation.md) · [原值交付](actrell/references/contracts.md)

## 安装

准备 Python 3.10+，把 actrell.tar.gz 解压到任意新目录。普通使用和本地署名只需标准库，受信签名另需 cryptography。下面从业务项目根目录执行，查看项目架构和文件创建位置。

~~~sh
mkdir -p "$HOME/tools"
tar -xzf /归档路径/actrell.tar.gz -C "$HOME/tools"
python3 -B "$HOME/tools/actrell/__main__.py" --project "$PWD" start --json '{}'
~~~

在 POSIX Shell 中也可以直接执行安装目录的 run。[通用 Skill](actrell/SKILL.md)引导宿主选择工作方法。宿主按当前入口读取 [CLI 接入](actrell/skills/actrell-cli/SKILL.md)或 [MCP 接入](actrell/skills/actrell-mcp/SKILL.md)。两者共用[命令签名](actrell/skills/actrell-protocol/SKILL.md#命令签名)、[请求模板](actrell/skills/actrell-protocol/SKILL.md#按意图选请求)和[字段规格](actrell/skills/actrell-design/SKILL.md#字段规格)。CLI 管理命令另查[管理接口](actrell/skills/actrell-cli/commands.md)。

完成设计后按需使用[编译](actrell/skills/actrell-compile/SKILL.md)、[架构开发](actrell/skills/actrell-develop/SKILL.md)和[多 Agent 协作](actrell/skills/actrell-multi-agent/SKILL.md)。升级时使用全新安装目录。

**MCP 是可选入口。** 由部署者安装 SDK 2.x 并注册本地 stdio 服务。已接通且绑定当前项目时，宿主优先使用现成工具。缺少 SDK、连接失败或绑定不明时可直接用 CLI 或嵌入的 Python 接续。编译、授权和选版通过 CLI 或 Python 办理。[安装、注册与故障处理](actrell/references/tools.md) · [切换入口与恢复](actrell/references/recovery.md)

### 可选的 Skill 发现示例

支持 ~/.agents/skills 和符号链接的宿主可按下例注册全部 Skill。日常发现只需通用 Skill，可以只执行前两行。用户也可以按宿主约定点名 $actrell 或直接指定通用 Skill 文件。

~~~sh
mkdir -p ~/.agents/skills
ln -s "$HOME/tools/actrell" ~/.agents/skills/actrell
for skill in actrell-protocol actrell-cli actrell-mcp actrell-design actrell-compile actrell-develop actrell-multi-agent; do
  ln -s "actrell/skills/$skill" ~/.agents/skills/"$skill"
done
~~~

## 宿主怎样选择工作方法

- **一次完成**。能直接求解就可以直接交付。需要保留资料或等待下一次消息时，一份只有 goal 和可选 rules 的声明即可使用通用记录和封存操作。
- **生成或复用**。`read {"ref":"architectures"}` 返回架构摘要和项目文件夹。宿主判断已有方法能否复用，按需编写文件，然后以名称和本次实参启动。[项目架构与版本修订](actrell/references/cli.md#项目架构)
- **外部架构包**。有独立原文、动态计算、依赖失效或自管数据库需求时，宿主在个人库编写架构包，按内容版本核对、授权、试跑和选版。[编译手册](actrell/references/compilation.md)

## 直接提出业务问题

**排查原因**

- 最近两周注册量涨了三成，付费人数却少了，结合投放、埋点和订单记录，帮我查清原因，先保留实例等我核对数据。
- 这个项目在本地一直能跑，到了 CI 偶尔超时，帮我从失败日志和最近的提交里找出触发条件，修好并验证。
- 我们每个迭代都在加班，交付却越来越慢，翻一下近三个月的需求变更、工单和代码评审记录，看看先改哪个环节最管用。

**探索方案**

- 我想把这个内部工具做成收费产品，从现有用法和同类产品的差评里找找，哪类人最可能为哪个功能付钱？
- 团队只有两个人，六周后要让第一批客户用起来，看看现有代码和客户访谈，第一版砍掉哪些功能还能解决他们最头疼的问题？
- 这套老系统要逐步迁到新平台，月底还得照常结账，帮我找出最适合先迁的一块，想清楚出了问题怎么切回来。

**做取舍**

- 这三家供应商的报价口径都不一样，按我们过去一年的实际用量算算，业务量翻倍后哪家最划算？
- 对照我的简历、两份录用通知和岗位描述，假如两年后想转做技术负责人，我该选哪份工作，还有什么值得在签约前问清楚？
- 结合这几套房源、我俩的通勤路线和孩子的接送时间，帮我挑出最值得周末实地看的两套房。

**找反例和遗漏**

- 假设这次上线后最重要的客户当天就要求回滚，对照发布方案、客户配置和历史故障，最可能是哪里出了问题？
- 这份调研报告认为降价能提高总收入，回到原始问卷和订单明细里找找，哪些证据最可能推翻这个结论？
- 假设明天有位新同事独自接手这个项目，请从搭环境到发布第一个版本逐步核对，把他可能卡住的地方写进 README。

## 高级参考实现 · 双图黑板

[双图黑板](actrell/architectures/blackboard/ARCHITECTURE.md)用来调试和验证复杂架构的表达能力。用 RUN start --json '{"name":"builtin/blackboard"}' 看表单，启动时保留 name。移除随包 architectures 目录后，宿主仍可生成项目声明、复用它们并运行外部包。

事实图保存观察与材料关系，判断图保存假设、推导和质疑。跨图引用记录计算实际使用的依据。难点在于材料更正后沿依赖重开受影响的结论，同时允许其余分支继续。两位成员并发修改同一依据时还要识别过期判断。黑板用架构自己的 SQLite 事务保存业务变化及重放结果。下列场景用于检查动态菜单、局部版本、组合提交和交接。

### 根据发现改变方向

黑板允许先调查、先提出假设、同时追查不同方向，或在交付前继续质疑。模型可选择“提交进展”合并处理发现和判断，也可单独改变调查方向。正式判断只使用已核实的证据。记录中可分别保留初步回答、核实条件、优先级、选择理由与状态。

例如外部答复尚未到齐时，先给出成立条件和阶段建议。原实例保留未解决的问题。收到补充材料后，黑板跟踪哪些成果需要重新核实。用 read 的 ref=stages 查历次阶段成果，ref=board 查问题与依赖。用户要求和质疑复核须解决。自行增加的必要方向可说明理由，先处理仍依赖它的事项，再调整必要性。已失效的主结论须重新核实。

### 顺着新线索追问

在同一项目中直接追问，宿主可查找相符的实例。也可以明确给出上次的实例号。例如，查付费人数下降时发现统计口径变了，可以这样接着问。

> 接续实例 ID，上周开始退款订单不再计入付费人数，把前后两周按同一口径重算后，原先关于用户流失的判断还有哪些站得住？

### 多 Agent 运行实例

> 核实今天能否赶上植物园末班接驳车。让一名成员核对离场记录并直接登记，另一名独立核对时刻表后回传。请根据实际材料汇总，结案时告诉我还有多少余量。

这次实测用同一个 File 实例。协调者把共同目标写进启动实参，分别向两位成员发送材料。甲核对闸机日志和步行时间。乙在独立会话里比较旧站牌和本周通知。协调者核对双方回传后提交判断。

| 材料 | 核对结果 |
| --- | --- |
| 甲拿到 17:08 离馆的闸机日志，闸机到南门步行 4 分钟 | 预计 17:12 到南门 |
| 协调者掌握南门到车站步行 7 分钟 | 预计 17:19 到站 |
| 乙看到工作日旧站牌 17:18、本周工作日改为 17:23、提前两分钟停检 | 当前适用的停检时间为 17:21 |

**按给定步行时间，能赶上，检票余量两分钟。** 协调者核对最终回执中的 delivery。若成员在核对期间又修改了材料，旧视图封存会被拒绝。此时应重新读取、核实受影响的计算，再决定是否交付。[完整实测与成本](docs/acceptance/ACTRELL_9.md)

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
    S[宿主 Skill 和公开手册] --> H
    H --> T[调查工具与子 Agent]
    T --> H
    H <-->|CLI · Python · MCP| K[Actrell 内核]
    K --> P[项目实例、事务、视图和恢复]
    K <-->|标准扩展契约| A[当前架构快照]
    D[宿主生成的项目声明] --> A
    B[双图黑板参考实现] -.显式选择.-> A
    X[外部架构] -.按项目选择.-> A
~~~

宿主组织分工、资料隔离和独立判断，启用署名后内核可核对具体提交主体和领取批次。共享写入使用同一项目、同一实例和各自读取的视图。成员退出时，接手人先查已提交记录，再处理尚未写入的发现。[多 Agent Skill](actrell/skills/actrell-multi-agent/SKILL.md)

## 参与者与接续

宿主给每个独立成员预置固定入口。CLI 用 RUN --profile <名称>，MCP 在 mcp 前指定相同选项，Python 用 Runtime(project, profile="<名称>")。默认配置为 default。签发方和主体共同确定受信身份。保管密钥和隔离资料由宿主负责。

领取成功后，菜单显示该成员可以执行的业务操作。多人争抢同一任务时，后到的成员能看到持有人和仍可办的方向。交班用 read 的 view_id 和 ref=handoff 展开释放与转交。接手者按实例号重新读取、领取并继续办理。[协作与签发](actrell/references/participation.md)

## 项目生命周期

1. 项目声明直接保存为可编辑的 JSON 文件，外部架构包存入个人库。可在 .actrell/config.json 显式绑定 architecture。新实例保存当时的定义、原文、代码和资料快照。
2. 用 start 创建实例，在两次提交之间自行选择工作方法。回执中的 phase 表示声明流程的当前状态。每件委托有独立的实例号，待补件或阶段交付时保留该实例。
3. 切换会话后用 read {} 按委托摘要、修订和完成状态找到实例，再按编号接续。通过 ref=events 查看阶段变化及成果。修改架构或项目绑定只影响新实例。
4. 由架构决定何时允许 finish。宿主确认整个实例结束后封存，正式回执 completed=true，之后可读取最终交付与历史记录。

## 运行接口

| 工具 | CLI 同形调用 | 用途 |
| --- | --- | --- |
| actrell_read | RUN read --json '{"ref":"authoring"}' | 取得能力目录、最小写法和项目目录。按 refs 的键查公开手册 |
| actrell_read | RUN read --json '{"ref":"architectures"}' | 查看架构、使用历史或按实例号接续 |
| actrell_start | RUN start --json '{"name":"称重","inputs":{"皮重克":35}}' | 按名称和实参创建具体实例 |
| actrell_act | RUN act --json '{"view_id":"视图号","action":"操作名","values":{}}' | 按该操作的 fields 填实际值 |

RUN 指安装目录的 run 或 `python3 /安装目录/actrell/__main__.py`。actions 按操作汇集字段和可选的判断原则。每个操作展示所需字段和 criteria，连续办理遇到 same_fields 时沿用上次同名表单。按 ref 展开操作，按 help_ref 查解释。CLI、Python、MCP 和展开的静态工具都要求显式传本人所见的 view_id。智能操作按相关依据核实，finish 需要包含该操作的当前修订视图，并在事务中复核业务条件。正常提交返回当前操作菜单与业务状态变化，传 full=true 或重新 read 可取全量视图。预演在参数中加 "check":true。一份视图可成功提交一次。断线后用原视图和原参数重放，预演或字段拒绝后仍可正式提交。长材料由宿主保存并核对版本，实例可持有项目相对路径。

[通用 Skill](actrell/SKILL.md) · [多 Agent Skill](actrell/skills/actrell-multi-agent/SKILL.md) · [CLI](actrell/references/cli.md) · [Python 和 MCP](actrell/references/tools.md) · [恢复](actrell/references/recovery.md)

## 让旧委托检验新方法

用 `read {"name":"称重","ref":"usage"}` 查看实际使用过的操作和办理路径。编辑候选架构文件后，用 diff 对比输入、转换和交付来源。再用 `read {"instance_id":"<实例号>","ref":"replay","against":{"name":"<候选架构>"}}` 检查历史委托会在哪一步遇到问题。宿主判断是否采用新版本。[查询与回放](actrell/references/cli.md#查询与回放)

## 架构作者

9.5 把宿主所需的业务判据保存在可执行定义中。DEFINITION.json 的四项为 architecture_version、contract_version、definition_id 和 definition。发布时一起携带 reviews/<definition_id>.json，按架构版本与定义号核验审核底稿和试跑记录。指引可选，存入 guidance/<definition_id>.json，按内容独立计版。新实例固定创建时的指引。[编译与发布](actrell/references/compilation.md) · [编写指引](actrell/references/guidance.md)

拒绝回执的 owner、rule_id 和 field 定位问题，help_ref 可查对应修复。常用工具和签名固定，追加的帮助通过 read 获取。同一视图内修正后再次触发同一问题时，系统补充局部示例或步骤。

架构包中的 `ARCHITECTURE.md` 与 `DEFINITION.json` 可以相互印证。正向核对时，逐项追踪原文要求在声明与程序中的实现。反向核对时，用 `RUN definitions <名称> --reconstruct <候选ID>` 提取声明和 Python 源码，交给未见原文的独立会话写出一份说明。保留首稿，逐项对照允许的路径、额外的约束和遗漏的例外，用实际试跑裁决分歧。[从执行材料反推](actrell/references/compilation.md#从执行材料还原原文)

用 RUN architectures 列出架构，RUN architectures project/名称 查项目定义，`RUN start --json '{"name":"库名/名称"}'` 查表单和授权状态，read 带 name 和 ref=original 查原文。参考黑板由架构自行管理 SQLite，测试用的投票与调研包位于 tests/fixtures/。

[架构包](actrell/references/authoring.md)可以提供 initialize、observe、tasks、act、evaluate 和独立的 maintenance。精确编辑使用 RUN maintain 或 Python 的 maintain，保留版本检查、预演、重放和审计。架构根据事实决定提供什么操作，宿主可自由选择合法方向。内核负责实例隔离、版本、请求幂等、并发和封存。通用记录默认开放。需要专有业务规则时可关闭通用记录。分工、复核和审批等业务规则由各架构定义。

## 存储和版本

- 9.5 使用独立的项目、定义、授权和试跑分区。旧实例由原版本接续。新项目架构先写文件，外部包按 9.5 重新编译与核对。
- ACTRELL_HOME 默认为 ~/.actrell。个人库在 architectures/。config.json 可配置其他库，例如 {"libraries":{"company":"/path/to/library"}}。同名时用 company/名称。
- 项目 .actrell/config.json 支持 {"storage":{"backend":"auto","path":".actrell/v9.5/instances","timeout_ms":5000}}。auto 沿用已有后端，新路径在支持锁与原子替换的 POSIX 环境优先用 file。也可指定 sqlite。
- 架构自有数据位于项目 .actrell/v9.5/data/实例号/。试跑使用独立的用户目录。架构可自行创建数据库，和内核后端自由组合。迁移时一并备份实例及其数据目录。
- Python 代码在宿主进程运行。trust 按名称和内容版本授权执行。需要沙箱时由部署环境隔离进程。修改原文、代码或资料后重新授权。已启动实例使用原快照。

## 开发与发布

~~~sh
python3 -B -m tools.render_references
python3 -B -m unittest
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
~~~

[版本说明](docs/CHANGELOG.md) · [9.5 独立安装与宿主验收](docs/acceptance/ACTRELL_95.md) · [架构开发](actrell/references/authoring.md) · [字段规格](actrell/references/contracts.md)
