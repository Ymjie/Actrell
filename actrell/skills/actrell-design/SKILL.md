---
name: actrell-design
description: 新建、修订或编译 Actrell 架构前通读。覆盖项目 JSON、架构包和 Python 扩展的全部设计能力，包括模型判断、流程、协作、交付与验证。
---

# 从委托推导架构

新建、修订和编译前，对照下列全部能力检查用户目标、材料、权限、允许的例外和交付条件。只选本次工作确实需要的能力。只给了模糊构想时先呈现实质取舍，用户已明确或授权代定时直接完成并注明代定部分。

**宿主模型负责判断和推进。** 每次读回执，核实材料，选择当前可用的操作并提交。先区分需要模型判断的问题和必须由程序拒绝的错误。同一步可以兼有两者。

只有工具入口时，`read {"ref":"authoring"}` 的 refs 列出可查手册。将键名作为 ref 单独读取，例如 `read {"ref":"protocol"}` 查请求模板，`read {"ref":"participation"}` 查署名与领取。

## 逐项映射

项目文件和架构包共用一份 JSON 定义，最小内容为 `{"goal":"可复用目标"}`。项目直接写这个对象，架构包以它作为 compile 的 --definition，导出后在 DEFINITION.json 的 definition 下。

| 业务需要 | 声明位置 | 写法与作用 |
| --- | --- | --- |
| 整体目标、原则、配置 | goal、rules、settings | goal 是目标文本。rules 字符串数组供宿主全程判断。settings 对象保存可复用配置，程序可从 ctx.definition 读取。 |
| 每次不同的材料 | inputs | 写字段规格，本次实参用 start 的 inputs 提供。空规格开放自定输入。只把启动必需的字段设为必填。 |
| 记录和接续 | records | 默认开放 record，按名称保存 value，修改带原 version。允许随时收集资料时可只用记录和交付。限定写入路径时设 false。 |
| 需要模型判断的一步 | intelligence | 按操作名声明。purpose 必填，写要判断的问题。guidance 是可选的原则数组。可绑定流程操作、开放的 record、finish 和程序操作。操作可用时回执才显示问题。 |
| 判断依据与独立性 | intelligence 的各项 | context 放相关 JSON 材料或引用，省略时绑定全实例修订。independent=true 由宿主安排独立复核。需要逐个核实所选对象时配合程序用 references=true 和 ctx.resolve。[智能行为](../../references/authoring.md#智能行为) |
| 强制次序、分支、循环 | flow | initial 指向 states 中的起点。每个状态的 actions 按操作名定义 to 目标状态和可选 fields 表单。指回本状态可重复，指向前面状态可返工。状态都要可达。保留 record、finish、retry。 |
| 可否结束 | states 中的 can_finish | 省略 flow 时默认开放 finish。使用 flow 时 can_finish 默认 false，设 true 开放 finish，可同时继续办理。每个状态至少有流程操作或可交付。持续工作可以设计成长期开放。 |
| 署名和分工 | participation | 规则数组，每条用 actions 列操作名，每个操作至多归一条。level 选 local 或有受信签发方的 verified。加 task 要求互斥领取，同一任务的选择放同一条。直接署名或由菜单生成领取和交接操作。启用时保留内部事件名 @claim、@release、@transfer。 |
| 异人复核、交接 | participation 的各项 | different_from 指向前置操作，两边均用 verified。带 task 时可用 release_by 指定同级或更高级别的署名操作，由其最近提交者解除遗留领取。[协作规则](../actrell-multi-agent/SKILL.md) |
| 交付内容 | finish | 默认手填 result。自定交付时每项写手填规格或单独写 from。用 input 取启动原值，或用 action 和 field 取流程中该操作最近一次成功提交的原值。可混用，全部自动取值时提交 {}。封存始终需要当前修订中含 finish 的视图。[原值交付](../../references/contracts.md) |
| 原文核对 | 架构包的 basis、gaps | basis 数组逐字引用 ARCHITECTURE.md 连续片段。gaps 数组记录未落实要求，清空后才能登记。项目文件省略两项。 |

## 字段规格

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

长材料保存到项目文件，保留路径和版本。参照[声明模板](#当场生成)组合字段与流程。

例如报修分派由模型读来信、判断故障所在。内核要求先登记组别和理由，再按原值交付。这个项目文件可以直接运行。

~~~json
{
  "goal": "按故障原因分派报修工单",
  "inputs": {"单号": {"type": "string"}, "来信": {"type": "string"}},
  "records": false,
  "intelligence": {"分派": {
    "purpose": "真正阻碍使用的是场地设备，还是预约系统？",
    "guidance": ["核对故障表现和已排除的原因。"]
  }},
  "flow": {"initial": "待判", "states": {
    "待判": {"actions": {"分派": {"to": "已判", "fields": {
      "组别": {"enum": ["设施组", "系统组"]}, "理由": {"type": "string", "minLength": 1}
    }}}},
    "已判": {"can_finish": true}
  }},
  "finish": {
    "单号": {"from": {"input": "单号"}},
    "组别": {"from": {"action": "分派", "field": "组别"}},
    "理由": {"from": {"action": "分派", "field": "理由"}}
  }
}
~~~

## Python 扩展与声明组合

同一架构可同时使用上述声明和下列同步函数。只实现有业务需要的函数。代码、依赖和资料与原文一起按版本保存。[程序契约](../actrell-develop/SKILL.md)

| 能力 | 入口与边界 |
| --- | --- |
| 初始化、持久状态 | initialize(ctx) 用 ctx.inputs 初始化 ctx.state 或 ctx.data_dir 中的私有数据。内核可选 File、SQLite，架构可另用私有 SQLite、文件或数据库。 |
| 观察、查询、动态菜单 | observe(ctx) 只读，返回事实、actions、can_finish 和 intelligence。用 ref、since、offset、limit 查局部、增量和分页。存在 flow 时仅可收窄当期操作和封存条件，省略 flow 时可动态提供操作和表单。 |
| 补充判断依据 | 固定问题和原则写入 JSON。observe 可只为同名操作补 context 等字段，同名字段覆盖声明。新问题需给 purpose。用 Reference 和 ctx.resolve 在事务内核实选择、歧义和版本。[组合提交与引用](../../references/authoring.md#组合提交与引用) |
| 业务事务 | act(ctx) 处理已校验的 ctx.action、ctx.values，可组合提交、保留阶段成果、更新状态和依赖。校验不通过抛 InvalidRequest。自管写入按 request_id 处理重放和中断，可用 [Database.apply](../../references/authoring.md#私有-sqlite)。 |
| 可复算的交付条件 | evaluate(ctx) 只读，返回缺口字符串数组。ctx.is_delivery 时对 ctx.values 中的完整交付复算。封存后可读 ctx.delivery。 |
| 并行任务 | tasks(ctx) 返回任务名到业务键数组，按对象和轮次领取。业务提交用 ctx.actor、ctx.task、ctx.tasks 核对对象和经办关系。[动态任务](../../references/participation.md#动态任务) |
| 精确维护 | maintenance(ctx) 单列维护操作和字段，经 maintain 调用，复用 act 的业务校验、事务和审计。 |

## 构造顺序

1. 从交付字段反推来源和必要步骤。为有取舍的操作写出问题、判断依据和要保留的结果，确保回执中有相应的判断指引。finish 永久封存。需要补件时明确保留进度的操作，给出何时继续调查、何时交付的判断原则。必须强制阻止提前交付时，用 flow 或 evaluate 校验可核实的条件。
2. 从起点走通每条合法路径，包括退回、更正和重开。跨阶段同名操作的交付来源字段规格须一致。更正会使核准失效时，要求重新核准后才能交付。
3. 按诊断的 path 或 entries 核对 flow.no_finish_path、finish.source_gap、participation.source_gap 和 participation.cycle。试验提前交付、缺字段、旧依据、替代路径和换人接手。用 read 查 events 和 records 接续，依据变化时重判。中断按 retry 回执[恢复](../../references/recovery.md)。

## 交付分支

- 项目文件写在 `.actrell/v9.4/architectures/<名称>.json`。用 read 的 name 和 ref=architecture 核对表单、版本、诊断。只设计时交付文件，保持零实例。办理时用 start 的 name 和 inputs，check=true 预演，trial=true 隔离试跑。按 actions 选择操作，act 传 view_id、action 和有值时的 values，封存后核对 completed 和 delivery。[请求表](../actrell-protocol/SKILL.md#按意图选请求)
- 外部包在 ACTRELL_HOME/architectures/名称/ 保留 ARCHITECTURE.md。按需附 architecture.py 或 architecture/__init__.py、references/ 和 requirements.txt。按内容版本 compile --check、核对授权 trust、登记候选、试跑和反推、提交核对、选版或导出。用 --behavior 查判断操作覆盖，--reconstruct 取执行材料。[架构包生命周期](../actrell-compile/SKILL.md)

## 当场生成

项目文件直接写 `.actrell/v9.4/architectures/<名称>.json`，UTF-8 单对象，最小内容 `{"goal":"<可复用目标>"}`。下面除 goal 外均可删减，相关引用一并调整。相同占位符对应同一名称。文件 inputs 写规格，start.inputs 写本次材料。settings 对象存配置。basis、gaps 留给[架构包编译](../actrell-compile/SKILL.md)。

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

## 使用事实与演化

1. 按[共用协议](../actrell-protocol/SKILL.md#检查与演化)取 usage，结合实例材料看办理步骤、循环路径、未用操作和交付来源。低频也可能是必要例外。只根据真实需求判断是否简化。
2. 用 versions 看已归档版本，ref=definition 查完整定义。编辑同一文件或写候选文件后用 diff 检查新增必填、路径和责任变化。换一件材料更少的委托再次核对。
3. 选择已封存、曾退回和在办的实例分别 replay。兼容只覆盖已走的路径。证据不足或程序架构用隔离试跑。原实例沿用启动快照。
4. 同名并发修订从独立候选按旧版本[原子替换](../actrell-cli/commands.md)。核对最终版本与候选内容。
