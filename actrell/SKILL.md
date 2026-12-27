---
name: actrell
description: 按任务设计、单独保存、复用和运行项目工作架构。需要跨会话接续、等待补件、反复核对或退回、按条件交付、署名认领、多人共享进度时主动考虑使用。用户点名已做好的架构（如“用××架构办这件事”）、指定实例号或明确要求 Actrell 时使用。
---

# 按任务组织工作

判断这件事值得保留哪些状态、哪些条件必须由程序检查。一次即可解决、无需留下可接续状态的工作，通常直接完成更快。需要跟踪修订、等待外部材料或让下一位接手时，可以当场为任务写一套小架构。自己决定调查、推理、工具和分工，向用户交付业务成果。

## 选择入口

以业务项目为根目录。优先使用已连接且确认绑定该项目的 actrell_define、actrell_start、actrell_read、actrell_act，直接传对象。缺工具、绑定不明或连接失败时，用本文件旁的 run（下称 RUN），也可用 python3 加同目录的 __main__.py。三种入口共用 JSON 参数。

~~~sh
RUN --project "业务项目绝对路径" start --json '{}'
~~~

在业务项目根目录可省略 --project。长参数用 --json - 从标准输入传入。无命令权限时可由 Python 宿主绑定项目调用 call_tool。仅支持 MCP 时按[服务手册](references/tools.md)诊断。切换入口沿用项目、ACTRELL_HOME、实例号和依赖，先核对上一笔写入。

## 点名架构与接续实例

架构是可复用的工作方法，实例是一次具体委托，有自己的材料、进度和结果。

- 用户点名已有架构办理新任务时，优先使用该方法。比如“用称重架构办下一批”，用 start {"name":"称重"} 查表单，再带返回的 name、version 和本批 inputs 创建新实例。只想了解架构时查表单或 RUN architectures 名称 即可。
- 名称可用唯一短名或库名/名称。遇到重名按 choices 核对，指代不清时再问。用户使用俗称时用 RUN architectures 核对已有方法和原文，例如双图黑板是 builtin/blackboard。明确点名的方法缺失时说明情况。
- 追问、补件、纠正或继续前次工作时，read {"instance_id":"ID"} 接手。知道方法名可用 read {"name":"称重"} 查相关正式实例。编号未知用 read {} 按 summary 和 completed 找到原实例。核对 inputs、records，流程先前的提交可查 ref=events。已封存时看 delivery。
- 自主选择方法时，用 start {} 看项目架构或绑定表单。结合目标判断能否复用。已有架构用 start {"name":"project/名称"} 查表单，加 inputs 创建新实例。绑定表单可直接填 inputs。open=true 时自行组织实参。已知要写的新架构也可直接创建。
- 分工前确定共享范围。启动实参和摘要对可读成员可见。独立复核和并行写入见[协作 Skill](skills/actrell-multi-agent/SKILL.md)。

## 当场生成

把可复用的方法写进 definition，把本次材料和要求放进顶层 inputs。宿主核对意思，内核校验结构和实参。新建时 name 写全 project/名称。实参齐全时直接一次 start 保存并启动。只设计方法或实参待补时，用 RUN define --json 传 name 和 definition，拿到表单后只需 start 传 name、version 和 inputs。

~~~json
{"name":"project/版本核对","definition":{"goal":"核对变更并记录影响","rules":["区分原文明示与推断"]},"inputs":{"委托":"核对两版通知的报名条件"}}
~~~

- 只有 goal 也能用。默认 record 写 {"name":"记录名","value":"内容"}，修改时带原记录的 version。finish 默认填 {"result":"成果"}。设想下一次委托少给一项材料，只有每次都需要的字段才设为必填。偶然出现的材料放在本次实参，或设 required=false。需要限定输入或交付，definition.inputs 和 definition.finish 分别写[字段规格](references/contracts.md)。
- 需要程序强制先后、分支、退回或交付时机时，给 definition 加 flow。流程操作只填 to 和可选 fields，判断目的写在 definition.intelligence.操作名.purpose。下例允许提交取样后交付或重新采集。

~~~json
{"records":false,"flow":{"initial":"待采集","states":{"待采集":{"actions":{"取样":{"fields":{"读数":{"type":"number"}},"to":"复核"}}},"复核":{"actions":{"重采":{"to":"待采集"}},"can_finish":true}}}}
~~~

- 交付必须沿用已登记的原值时，写 "finish":{"实测值":{"from":{"action":"取样","field":"读数"}}}，启动字段可用 {"from":{"input":"批号"}}。封存时核对 sources，只填 fields，全部自动取值时 values 填 {}。
- 署名操作在 definition 加 "participation":[{"actions":["取样"],"level":"local","task":"采集"}]。task 表示先领取，省略即可直接署名。受信异人复核见[协作契约](references/participation.md)。
- check=true 只预演。看到 flow.no_finish_path 时核对持续运行或返工路径。同名不同内容先核对现有定义，再另存或带原 version 修订。[项目复用与命令](references/cli.md)
- 复杂权责和工作方法按需看[设计 Skill](skills/actrell-design/SKILL.md)。需要动态操作、跨字段复算或依赖失效时，用 [Python 扩展](references/authoring.md)和[编译手册](references/compilation.md)办理版本授权、试跑和核对。遇到外部原文的编译提示时使用[编译 Skill](skills/actrell-compile/SKILL.md)。

## 顺着当前回执执行

根据当前目标、成果和 gaps 选 actions 中的完整操作名。按 purpose、context、guidance 判断，按 fields 填 values。选中项有 ref 或 context_ref 时用 read 的 ref 展开。字段末尾 ? 表示可省略，填写时去掉。数组按元素结构填，enum 选一项，= 后是固定值或默认值。

~~~sh
RUN act --json '{"instance_id":"ID","view_id":"本人所见视图号","request_id":"本次唯一编号","action":"操作名","values":{}}'
~~~

有 @join 时可用它申请本地身份，使用唯一随机 request_id。本人保留 @join 返回的 credential，后续回执只给公开身份。署名时在 read 和 act 顶层显式传本人 credential，act 另传最新本人 view_id，核对 actor.actor_id。按 tasks 找任务，用 @claim 领取，@release 释放或 @transfer 指定接手者的公开 actor_id。按当前菜单填写，多个同类在办任务用顶层 task_id 指定。[署名与交接](references/participation.md)

使用刚收到的 view_id 继续。mode=delta 仍给出完整操作菜单，业务观察只更新变化部分。引用业务对象时用回执中的短号或架构允许的名称。字段拒绝沿用 values，按 field、need 修正。冲突后先核对 latest、changes 和有关材料，再决定如何提交。写入中断时按原 request_id 和原参数重放。[接续与恢复](references/recovery.md)

等待补件或需要交接时保存阶段结果、依据和待办，保留实例。整件工作完成且当前有 finish 时，用 act 提交 finish，核对 completed=true 和 delivery。长成果保存在业务项目，按字段引用文件及版本。
