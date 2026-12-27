---
name: actrell-protocol
description: Actrell 共用请求契约。填写 read、start、act，声明流程与交付来源，处理视图、署名、任务、重放和封存时使用。
---

# 请求与回执

每次提交一个命令和一个 JSON 对象。按[请求表](#按意图选请求)选一行，按[签名](#命令签名)补顶层参数。生成前通读[架构设计](../actrell-design/SKILL.md)再写[声明](#当场生成)，续办从[视图](#按回执推进)开始。

## 定义与作用域

| 名称 | 取值来源 | 有效范围 |
| --- | --- | --- |
| name | 项目文件名去掉 .json，或库名/名称 | 一个抽象架构，重名按 choices 选全名 |
| version | 架构表单或详情 | 该名称的内容版本，修订填所见旧版 |
| definition_id | 架构或编译回执 | 一份确定的可执行定义 |
| instance_id | 启动回执或实例清单 | 一次委托，i- 正式，t- 试跑 |
| revision | 实例回执 | 该实例整体修订号 |
| view_id | 本人所见含目标操作的回执 | 实例、参与者、可用操作和判断依据 |
| request_id | 调用方为每次新写入生成随机唯一串 | 原请求重放沿用，改内容重新生成 |
| ref | 回执给出的引用或[公开引用](#读取引用) | 架构查询或当前实例详情 |

## 命令签名

`?` 表示顶层可省，省略时移除整个键。未标类型为非空字符串。签名只说明允许的键，具体组合见下表。

~~~text
read(instance_id?, name?, ref?, query?, version?, against?:object, since?:integer, offset?:integer, limit?:integer, credential?)
start(name?, inputs?:object, version?, definition_id?, trial?:boolean, credential?, check?:boolean)
act(instance_id, action, values?:object, view_id?, request_id?, credential?, task_id?, expected_revision?:integer, check?:boolean, full?:boolean)
~~~

## 按意图选请求

替换 `<占位符>`。架构用 name，实例用 instance_id。inputs、values 按表单填实际值，空表单传 {}。各行独立。

| 意图 → 返回 | 命令 | JSON 对象 |
| --- | --- | --- |
| 检索架构 → architectures、directory | read | `{"ref":"architectures","query":"<关键词>"}` |
| 生成前取完整设计说明、手册索引和项目目录 → detail、refs、directory | read | `{"ref":"authoring"}` |
| 核对文件 → 版本、表单、诊断 | read | `{"name":"<架构名>","ref":"architecture"}` |
| 找委托 → instances、trials | read | `{}` |
| 按架构找正式实例 → instances | read | `{"name":"<架构名>"}` |
| 接手 → 当前视图或交付 | read | `{"instance_id":"<实例号>"}` |
| 展开 → detail 或单操作视图 | read | `{"instance_id":"<实例号>","ref":"<引用>"}` |
| 发现 → project 或绑定表单 | start | `{}` |
| 点名 → 启动表单 | start | `{"name":"<架构名>"}` |
| 新办 → 实例和初始视图 | start | `{"name":"<架构名>","inputs":{}}` |
| 提交一步 → 新视图或交付 | act | `{"instance_id":"<实例号>","view_id":"<本人视图号>","request_id":"<本次唯一号>","action":"<操作>","values":{}}` |

- 省 query 列全部。先用宿主文件工具在 directory 写[架构文件](#当场生成)。只设计时按名核对后交付。点名使用已有架构时可直接启动。
- 点名方法先按原名查询表单，user/名称 指个人库，project/名称 指项目文件。start 省 inputs 查表单，显式传 {} 也会创建实例。open=true 允许自定实参。已绑定架构可省 name。加 version 核对所见文件。外部包可用 definition_id 选候选。
- trial=true 创建隔离试跑。check=true 预演，start 核对 diagnostics，act 核对 would_phase 或 would_complete。正式办理去掉 check 和 trial。

## 按回执推进

1. read 清单按 summary、completed 定位，再按 instance_id 接手。name 与 instance_id 二选一。核对 inputs、phase、records、observation、gaps。completed=true 时取 delivery 结束。
2. 选择 actions 的完整键作 action。按 purpose、context、guidance 判断。操作缺字段或依据时按 ref 或 context_ref 展开。将 fields 转成 values，保留嵌套层级。字段尾 ? 表示选填，去掉标记，?? 还原为字面问号。enum 选一，= 后为固定值或默认值，数组按元素规格填。
3. 每次 act 优先带本人 view_id 和新 request_id。view_id 只传 act。判断、受保护操作和 finish 必须有本人对应视图。要求整个实例修订一致才加 expected_revision。成功后直接用新菜单继续。
4. mode=delta 整体替换 actions、tasks、blocked、source。observation 按直接子键合并并删 removed_observation，返回 gaps 时整体替换。基线丢失或换人用完整 read，下一笔 act 可加 full=true。
5. finish 会让实例永久只读，结果中写“待补件”也会封存。还有未完成的必答项时，用 record 或业务操作记录依据和缺口，保留实例号接续。确认整件委托完成后再选 finish。

| 约束 | act.action | values |
| --- | --- | --- |
| 通用记录，value 可为任意 JSON，修改时在 values 加记录的整数 version | record | `{"name":"<记录名>","value":"<值>"}` |
| 默认封存，成功核对 completed=true 和 delivery。自定义只填 fields，核对 sources 或 sources_ref，全部自动取值传 {} | finish | `{"result":"<成果>"}` |
| interrupted 时由原提交者恢复，沿用原请求号，可省 view_id | retry | `{}` |

## 读取引用

查公开说明时只传 ref。authoring 返回完整设计说明，refs 的键可继续作为 ref 读取对应手册，例如 protocol 查本协议，participation 查署名与领取。查询实例内容时另传 instance_id。

read 的 ref 原样传入。action/<操作> 返回仅适用该操作的视图。普通 detail 用于查证，继续用已有对应视图。引用有 inputs、original、definition、records、record/<记录名>、events、gaps、observation、delivery_sources、tasks 及事件的 proof_ref。试跑用行为视图，原文留给核对者。

since 为已知非负修订，events 只取其后事件。分页 offset 从 0 起，limit 默认 20，范围 1–200。下一页沿用查询条件，offset 取 next_offset。

## 署名与任务

actor_id 是公开主体号，credential 是本人凭据引用。task_id 定位实例内工作，claim_id 表示一次领取，随本人视图核验。blocked 列阻塞原因，实际只能选 actions 中的键。

| 条件 | act.action | values |
| --- | --- | --- |
| 申请本地身份 | @join | `{}` |
| 领取可用或预留给本人的任务 | @claim | `{"task_id":"<任务号>"}` |
| 释放本人或获授权解除的领取 | @release | `{"task_id":"<任务号>"}` |
| 预留给接手者 | @transfer | `{"task_id":"<任务号>","to":"<接手者公开主体号>"}` |

- @join 从匿名视图申请，省略 credential，单独保留返回的 credential。verified 向受信方申请。署名 start、read、act 顶层显式传本人 credential，核对 actor.actor_id。
- 领取、释放、转交从 tasks 取任务号放在 values。业务操作沿用领取后的视图，持有多项同类任务时在顶层加 task_id。无 task 的署名操作直接提交。转交后接手者用本人身份 read 再领取。[验签与交接](../../references/participation.md)

## 当场生成

新建或修订前按[完整设计说明](../actrell-design/SKILL.md)逐项选择声明、模型判断、协作、交付和程序能力。工具端用 read 的 ref=authoring 取同一份说明。

项目文件直接写 `.actrell/v9.3/architectures/<名称>.json`，UTF-8 单对象，最小内容 `{"goal":"<可复用目标>"}`。下面除 goal 外均可删减，相关引用一并调整。相同占位符对应同一名称。文件 inputs 写规格，start.inputs 写本次材料。settings 对象存配置。basis、gaps 留给[架构包编译](../actrell-compile/SKILL.md)。

~~~json
{
  "goal":"<可复用目标>","rules":["<判断原则>"],"records":false,
  "inputs":{"<输入名>":{"type":"<输入类型>"}},
  "flow":{"initial":"<起点>","states":{
    "<起点>":{"actions":{"<操作>":{"to":"<终点>","fields":{"<字段>":{"type":"<字段类型>"}}}}},
    "<终点>":{"can_finish":true}
  }},
  "intelligence":{"<操作>":{"purpose":"<判断问题>","guidance":["<判断原则>"]}},
  "participation":[{"actions":["<操作>"],"level":"local","task":"<任务名>"}],
  "finish":{"<交付项甲>":{"from":{"input":"<输入名>"}},"<交付项乙>":{"from":{"action":"<操作>","field":"<字段>"}}}
}
~~~

### 字段规格

inputs、操作 fields 和手填 finish 都是字段名到规格对象的映射。只使用下表允许的键。{} 接受任意有限 JSON 值。

| 适用范围 | 允许键与取值 |
| --- | --- |
| 通用 | description 字符串。type 取下列类型名。enum 为非空值数组。anyOf 为非空规格数组，与 type、enum 互斥 |
| 命名字段 | required 布尔值，默认必填。选填设 false。default 提供合法默认值，和 required=true 互斥 |
| string | minLength、maxLength 非负整数 |
| integer、number | minimum、maximum 数值，含边界 |
| boolean、null | 通用键，类型名用字符串 |
| array | items 为单份元素规格，minItems、maxItems 非负整数，uniqueItems 布尔值 |
| object | fields 为固定字段映射，或 additionalProperties 为任意键共用的值规格 |

固定值用 `{"enum":["<唯一允许值>"]}`，保留值的实际类型。必填单选字段可由表单自动补齐。必须显式确认时单设操作。键和单串上限 1024 字符，实参、操作值各 4096，定义 16384。[嵌套规格](../../references/contracts.md)

### 引用约束

- initial、to 指向已声明状态。每个状态从起点可达，且有操作或 can_finish=true。操作只放 to 和可选 fields。自环指回本状态。flow.no_finish_path 时核对受影响状态和返回路径。record 默认开放，records=false 关闭。保留 record、finish、retry。
- intelligence 以操作名索引，purpose 必填。可加任意 JSON 的 context、字符串数组 guidance、布尔值 independent 和 references。独立判断由宿主组织。Python 可为同名操作只补充动态字段。[依据与引用](../../references/authoring.md#智能行为)
- participation 每操作只归一条规则，同一任务的操作放一组。level 取 local 或 verified，省 task 直接署名。different_from 指另一项 verified 来源操作，两者均须 verified。有 task 才可加 release_by，指同级或更高等级的署名操作。启用时保留[四个身份操作](#署名与任务)。
- finish 每项选手填规格或单独的 from。input 指已声明输入。action、field 指流程中最近成功提交的字段，跨阶段同名操作的该字段规格（含 description）须一致。缺值按 gaps 补齐。

## 检查与演化

| 意图 → 返回 | 命令 | JSON 对象 |
| --- | --- | --- |
| 查看完整定义 → definition | read | `{"name":"<架构名>","ref":"definition"}` |
| 历史内容版本 → versions | read | `{"name":"<项目架构名>","ref":"versions"}` |
| 对比左到右 → differences | read | `{"name":"<原架构>","ref":"diff","against":{"name":"<新架构>"}}` |
| 按版本汇总 → versions | read | `{"name":"<架构名>","ref":"usage"}` |
| 检验旧实例 → status | read | `{"instance_id":"<实例号>","ref":"replay","against":{"name":"<目标架构>"}}` |

架构详情、定义、实例筛选、汇总和对比左侧可加 version。against 内可加目标 version。项目版本取 versions，省略时读取当前文件。检查 diagnostics 的 path 或 entries。回放结果 compatible、incompatible 或 insufficient，核对 at、action、field 和 reason。[演化步骤](../actrell-design/SKILL.md#使用事实与演化)

## 异常分支

accepted=false 表示拒绝。连接中断时先确认是否已提交。[恢复细则](../../references/recovery.md)

| 条件 | 下一步 |
| --- | --- |
| field、need | 沿字段路径修正，保留已校验 values。数组数字键为下标 |
| 身份或领取变更 | 核对主体与 tasks，换人重新 read，再按当前权限办理 |
| 版本、引用冲突或操作退出 | 核对 changes、current、latest，必要时 read。重新判断后用新视图和新请求号 |
| finish.incomplete | 按 gaps 或其引用补齐，取得含 finish 的当前视图 |
| act 结果未知 | 原身份、原编号、原参数重放。reused 或 observation_error 后 read 取现状 |
| start 结果未知 | 查实例清单和实参，确认尚未创建再重提 |
| 架构文件错误或冲突 | 按 path 和 field 修文件，再查版本及诊断。并发修订用[受保护替换](../actrell-cli/commands.md) |
