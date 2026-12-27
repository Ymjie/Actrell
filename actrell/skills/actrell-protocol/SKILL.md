---
name: actrell-protocol
description: Actrell 共用请求契约。填写 read、start、act，处理视图、任务、重放和封存时使用。
---

# 请求与回执

每次一个命令和一个 JSON 对象。执行时只读本人当前 actions，照抄一个完整键作 action。空表单省略 values。finish 有 sources 且 fields 为空时直接提交操作名，自动取值。有 ref 或 context_ref 时先按需展开，再按 fields 填业务值。生成或修订前通读[架构设计](../actrell-design/SKILL.md)。

## 命令签名

? 表示可省，省略时删除整个键。未标类型为非空字符串。name 是项目文件名去掉 .json，或库名/名称。instance_id 定位一次委托。view_id 定位本人所见的菜单，每份只可成功提交一次。

~~~text
read(instance_id?, view_id?, name?, ref?, query?, version?, against?:object, since?:integer, offset?:integer, limit?:integer)
start(name?, inputs?:object, version?, definition_id?, trial?:boolean, check?:boolean)
act(view_id, action, values?:object, expected_revision?:integer, check?:boolean, full?:boolean)
~~~

## 按意图选请求

替换 `<占位符>`。架构用 name，实例用 instance_id。inputs、values 按表单填实际值，空实参传 {}。各行独立。

| 意图 → 返回 | 命令 | JSON 对象 |
| --- | --- | --- |
| 检索架构 → architectures、directory | read | `{"ref":"architectures","query":"<关键词>"}` |
| 生成前取完整设计说明、手册索引和项目目录 → detail、refs、directory | read | `{"ref":"authoring"}` |
| 核对文件 → 版本、表单、诊断 | read | `{"name":"<架构名>","ref":"architecture"}` |
| 找委托 → instances、trials | read | `{}` |
| 按架构找正式实例 → instances | read | `{"name":"<架构名>"}` |
| 接手 → 当前视图或交付 | read | `{"instance_id":"<实例号>"}` |
| 展开 → detail 或局部菜单 | read | `{"view_id":"<本人视图号>","ref":"<引用>"}` |
| 发现 → project 或绑定表单 | start | `{}` |
| 点名 → 启动表单 | start | `{"name":"<架构名>"}` |
| 新办 → 实例和初始视图 | start | `{"name":"<架构名>","inputs":{}}` |
| 提交一步 → 新视图或交付 | act | `{"view_id":"<本人视图号>","action":"<菜单键>","values":{"<字段>":"<业务值>"}}` |
| 空表单或领取 | act | `{"view_id":"<本人视图号>","action":"<菜单键>"}` |

- 省 query 列全部。先用宿主文件工具在 directory 写[架构文件](../actrell-design/SKILL.md#当场生成)。只设计时按名核对后交付。点名使用已有架构时可直接启动。
- 点名方法先按原名查询表单，user/名称 指个人库，project/名称 指项目文件。start 省 inputs 查表单，显式传 {} 也会创建实例。open=true 允许自定实参。已绑定架构可省 name。加 version 核对所见文件。外部包可用 definition_id 选候选。
- trial=true 创建隔离试跑。check=true 预演，start 核对 diagnostics，act 核对 would_phase 或 would_complete。正式办理去掉 check 和 trial。

## 按回执推进

1. read 清单按 summary、completed 定位，再按 instance_id 接手。name 与 instance_id 二选一。核对 inputs、phase、records、observation、gaps。completed=true 时取 delivery 结束。
2. 选择 actions 的完整键作 action。按 purpose、context、guidance 判断。操作缺字段或依据时按 ref 或 context_ref 展开。将 fields 转成 values，保留嵌套层级。字段尾 ? 表示选填，去掉标记，?? 还原为字面问号。enum 选一，= 后为固定值或默认值，数组按元素规格填。
3. 本次 act 用含目标操作的本人 view_id。预演或字段拒绝后可用原视图修正。正式成功后直接用新菜单和新视图继续。仅要求整体修订相等时加 expected_revision。署名与任务定位自动完成，先领取再开展独占工作。
4. 每次替换整个 actions、blocked、waiting。mode=delta 时按直接子键合并 observation，删除 removed_observation，收到 gaps 时整体替换。保留启动时的实例号，中途丢失上下文或换人按实例号 read。act 可加 full=true 取完整背景。
5. finish 会让实例永久只读，结果中写“待补件”也会封存。还有未完成的必答项时，用 record 或业务操作记录依据和缺口，保留实例号接续。确认整件委托完成后再选 finish。

| 约束 | act.action | values |
| --- | --- | --- |
| 通用记录，value 可为任意 JSON，修改时在 values 加记录的整数 version | record | `{"name":"<记录名>","value":"<值>"}` |
| 封存只填 fields 中的键，含 result 才填 result。全部自动取值时省略 values。成功核对 completed=true 和 delivery | finish | `{}` |
| interrupted 时由原提交者恢复，用恢复菜单的 view_id | retry | `{}` |

## 读取引用

查公开说明时只传 ref。authoring 返回完整设计说明，refs 的键可继续作为 ref 读取对应手册，例如 protocol 查本协议，participation 查署名与领取。查询实例内容时另传 instance_id 或 view_id，二选一。

read 的 ref 原样传入。action/<操作> 返回仅适用该操作的视图。普通 detail 用于查证，继续用已有对应视图。引用有 inputs、original、definition、records、record/<记录名>、events、gaps、observation、delivery_sources、tasks 及事件的 proof_ref。试跑用行为视图，原文留给核对者。

since 为已知非负修订，events 只取其后事件。分页 offset 从 0 起，limit 默认 20，范围 1–200。下一页沿用查询条件，offset 取 next_offset。

## 署名与任务

- 选当前菜单中的领取或业务键，含限定名时逐字照抄。只剩一个对象时，操作名可能恢复为原名，按 targets 核对目标。actions 为空且 waiting 显示他人占用时，报告等待或交接，blocked 查看受信身份或前置条件。menu_ref 带 next_offset 时按该引用翻页，各页用各自视图。
- 交班按 handoff_ref 展开，选释放或转交。转交的 values 填 {"接手者":"<公开主体号>"}。接手者按实例号 read，ref=actor 取 detail.actor_id，转交后重新读取并领取。[协作](../actrell-multi-agent/SKILL.md)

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
| 身份或领取变更 | 核对 blocked 与 waiting，换人重新 read，再按当前权限办理 |
| 版本、引用冲突或操作退出 | 核对 changes、current、latest，必要时 read。重新判断后用新视图 |
| finish.incomplete | 按 gaps 或其引用补齐，取得含 finish 的当前视图 |
| act 结果未知 | 原接入配置、原视图、原参数重放。reused 或 observation_error 后 read 取现状 |
| request.conflict、view.used 或视图淘汰 | 核对原结果和 latest，缺少菜单时按实例号 read |
| start 结果未知 | 查实例清单和实参，确认尚未创建再重提 |
| 架构文件错误或冲突 | 按 path 和 field 修文件，再查版本及诊断。并发修订用[受保护替换](../actrell-cli/commands.md) |
