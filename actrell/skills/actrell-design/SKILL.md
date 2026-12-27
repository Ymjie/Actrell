---
name: actrell-design
description: 设计或修订项目 JSON 与架构包。按委托选择判断、流程、交付、协作、指引及程序扩展。
---

# 从委托推导架构

从能满足目标的最小定义开始。只对必须成立的条件和先后关系施加强制约束。为探索保留替代路径，让宿主自行选择工具、分工和推理顺序。

用 read {"ref":"authoring"} 获取本页、项目目录 directory 和专题索引 refs。项目声明写入 .actrell/v9.5/architectures/<名称>.json，最小声明为 {"goal":"核对本批交接记录"}。本次材料在 start.inputs 填写。含 Python 的架构包写在 config 返回的 home 下的 architectures/<名称>/。

## 逐项映射

- goal 写目标，rules 数组写全程原则，settings 保存程序配置。默认开放 record，严格办理设 records=false。
- inputs 写启动规格。让宿主判断的操作在 intelligence 下写 purpose、必要判据数组 criteria 和相关 context。独立复核用 independent，局部引用用 references。[判断与动态材料](../../references/authoring.md#智能行为)
- 强制次序用 flow。initial 指向起点，states 的每个状态列 actions 和可选 can_finish。操作只写 to 和 fields。record、finish、retry 是保留名。有流程时仅 can_finish=true 的状态开放封存。[退回与再办](../../references/compilation.md#声明)
- finish 默认手填 result。每个自定义字段写手填规格或 from，原值可取 input 或最近一次成功 action 的 field。[字段与交付](../../references/contracts.md)
- participation 按 actions 设署名 level，可选 task、release_by 和 different_from。领取、释放和转交由系统事件 @claim、@release、@transfer 办理。[署名及领取](../../references/participation.md)
- 可复算条件、动态操作和持久状态用 [Python 扩展](../actrell-develop/SKILL.md)。initialize(ctx) 初始化，observe(ctx) 提供事实，tasks(ctx) 列任务，act(ctx) 写入，evaluate(ctx) 查缺口，maintenance(ctx) 提供精确维护。
- 影响判断的语义写入定义。解释、修复和示例写入[指引](../../references/guidance.md)。有独立原文的包按[编译与核对](../actrell-compile/SKILL.md)发布。

## 字段规格

字段名映射到规格对象，默认必填。声明写 {"数量":{"type":"integer","minimum":0},"备注":{"type":"string","required":false}}，回执才显示选填标记 备注?。description 仅写必要含义，{} 接受任意有限 JSON。嵌套、枚举与默认值见[完整规格](../../references/contracts.md#字段规格)。

例如把来信分派给合适的班组，交付时由程序沿用分派决定。

~~~json
{
  "goal": "按故障原因分派报修工单",
  "inputs": {"单号": {"type": "string"}, "来信": {"type": "string"}},
  "records": false,
  "intelligence": {"分派": {
    "purpose": "真正阻碍使用的是场地设备，还是预约系统？",
    "criteria": ["核对故障表现和已排除的原因。"]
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

## 当场生成

替换占位符，除 goal 外按需删减，连同相关引用一起调整。项目文件直接保存这个对象。

~~~json
{
  "goal":"<可复用目标>","rules":["<判断原则>"],"records":false,
  "inputs":{"<输入名>":{"type":"<输入类型>"}},
  "flow":{"initial":"<起点>","states":{
    "<起点>":{"actions":{"<操作>":{"to":"<终点>","fields":{"<字段>":{"type":"<字段类型>"}}}}},
    "<终点>":{"can_finish":true}
  }},
  "intelligence":{"<操作>":{"purpose":"<判断问题>","criteria":["<判断原则>"]}},
  "participation":[{"actions":["<操作>"],"level":"local","task":"<任务名>"}],
  "finish":{"<交付项甲>":{"from":{"input":"<输入名>"}},"<交付项乙>":{"from":{"action":"<操作>","field":"<字段>"}}}
}
~~~

用 read 的 name 和 ref=architecture 核对文件、诊断和 guidance_path。只设计时保持零实例。需要执行时带 name、inputs 启动。check=true 预演，trial=true 隔离试跑。

## 使用事实与演化

先查 usage 和 versions，再用 diff 对照变更，选已封存和退回过的实例 replay。程序架构用试跑核验。[版本与回放](../../references/cli.md#查询与回放)
