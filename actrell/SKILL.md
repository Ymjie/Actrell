---
name: actrell
description: 用户要求使用 Actrell、开发 Markdown 架构、按指定架构完成工作或接续实例时，使用这套统一协议。
---

# Actrell 6 宿主协议

在工作项目根目录执行本文件同目录的 `run`，下文记为 RUN。其他目录用 `RUN --project 项目根目录 子命令`。原生 Windows 用 `py -3 -X utf8 路径/actrell/__main__.py`。所有 JSON 参数都可以传 `-` 从标准输入读。只通过 CLI 读写实例。根据原文理解组织和验收，自己规划、实际执行并核对语义。

## 开始或接续

1. 已有 ID 时直接 `RUN context ID`，有记忆标识则加 `--memory M`。可用 `RUN instances` 找回 ID。`RUN context ID --ref original` 查看创建时的原文，`--ref definition` 查看完整生效定义。按 active 里的 W 编号展开已领工作，确认进度后接续。
2. 新任务运行 `RUN architectures` 和 `RUN architectures NAME`。读取 original。若 definition 已有值，照 inputs 用 `RUN activate NAME '输入JSON'`。保存 instance_id，出现 context_error 时用该 ID 继续查询。
3. 首次登记由你阅读 original，按 guidance、extraction 提取 JSON。给原文没有命名的角色、工作和数据自行取名。把所有可选场景都纳入定义，当前任务的具体值只放进输入。逐字摘录关键依据到 basis，协作和语义验收写入 rules。把无法落实的强制规则列入 gaps。
4. `RUN activate NAME '输入JSON' --version 原样复制的版本 --definition '定义JSON'`。定义可用 `--definition -` 从标准输入读。先在下方核对提取内容，也可加 `--check` 预览 audit。冲突时重读同名架构，按 errors 的 field 和 message 修正。

## 登记前核对

- 输入和提交用字段名到规格的映射，默认必填，给出 default 后可省略。type 用 string、integer、number、boolean、array、object 或 reference。数组用 items、minItems、uniqueItems。对象用 fields，任意键同类型的字典用 additionalProperties。原文没有给出固定选项时不要硬编码当前值。详情见[契约](references/contracts.md)。
- roles 按角色名写 duties。成员名单绑定输入名 participants。明确限制材料类型才写 materials。人数上限用 parallel 绑定输入名或常数。开放规划、增设角色分别对应 open、dynamic_roles。
- kinds 按工作类型写 role 和 submission。由参与者选择、判断或计算的字段必须可填写，省略 bind。只有直接复制相同类型的已知值才用 bind。按人唯一用 key 为 `$participant`，允许替换时加 replace 为 true。review 是内核保留的复核工作类型。条件复核用 reviewer 指定核验角色，实际需要时再在提议中要求 review。每次都要复核才在类型上设 review 为 true。
- completion.final 指向最终工作，requires 数组列必需的前置工作类型。逐项覆盖用 covers 数组，每项为 `{"kind":"前置类型","field":"对应提交字段","input":"清单输入字段"}`，即使本次没有传清单也要提取。人员名单、候选值列表通常无需逐项产出。最终必须引用已采纳成果时，将引用数组的字段名放入 completion.references，如 `["依据"]`，内核会自动生成该字段。无相应要求时 covers、references 均填空数组。

## 执行循环

- `RUN advance ID` 读取目标、规则、活动工作、剩余名额、近期结果、待核验 decisions 及缺口 gaps。**只有正式 advance 返回 completed 为 true 才完成**。取回 final 指向的成果交付。封存后可查询，纠错另开实例。
- 按缺口和已有结果自主设计下一步。`RUN propose ID '{"kind":"类型","objective":"目标"}'` 创建一份工作。按需加 role（角色名）、materials（已采纳 R 编号数组）、inputs（本工作资料对象）、requirements 与 acceptance（字符串数组）、submission（新增字段规格）、review（布尔）、reviewer（核验角色）。固定类型会自动合并角色及必填字段。open 为真时可自创类型。动态角色用单独的 `RUN propose ID '{"role":{"name":"角色名","duties":"职责","kinds":["允许类型"]}}'`，须已允许 dynamic_roles。每批提议后 advance 使队列就绪。
- `RUN claim ID --by 参与者` 返回 works，默认按剩余名额领取，可加 `--work W1` 或 `--limit 1`。按 assignment、materials、requirements 和 acceptance 执行，自己做或分派，保存每份的 claim。独立核验要换实际参与者。待领为空时检查 active，等待进行中的工作，或继续规划。
- `RUN context ID --ref R1` 读取确切成果的 detail。可展开 W 编号、state（当前采纳关系）、works、results、roles。涉及替换时核对最新引用。
- 按领取回执的 submission 和 template 自检，用 `RUN submit ID 领取凭据 '字段值JSON'` 直接提交字段对象。出错修正同一领取，成功后 advance。要求复核时内核自动生成 review 工作，核实 target 后提交 approved 布尔值和 reason 字符串。退回后新建修正工作。
- 受阻用 `RUN submit ID 领取凭据 --control block --reason 原因`。恢复用 `--control resume`，释放重领用 `--control release`，资料失效或放弃用 `--control cancel`。释放和取消使旧凭据失效。
- `RUN memory ID --content 'Markdown'` 创建独立记忆，保存 memory_id 和 version。`RUN memory ID M` 读取，`RUN memory ID M --version 当前版本 --content '全文'` 更新。记忆记录思路、待办和引用，正式事实以回执为准。交接时提供 ID 和 M。

实例写操作可加 `--request-id 唯一键` 重放相同请求，`--expected-revision 数字` 防止覆盖并发变化。`--check` 仅预演，would_complete 不能确认完成。开发架构时查阅[创作](references/authoring.md)、[可选约束](references/constraints.md)和[验证](references/testing.md)。
