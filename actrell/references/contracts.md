# 数据契约

设计架构时查[架构设计](../skills/actrell-design/SKILL.md)，确定哪些值由宿主判断、哪些由程序校验或直接取自已有提交。

启动时 inputs 描述输入规格，open=true 时可自由组织输入。每个 actions 项通过 fields 描述值的结构，purpose、context、criteria、independent 按业务需要出现。连续办理时，same_fields 表示沿用同名操作上次显示的字段规格。将引用原样交给 read 的 ref 获取单项详情。

字段名末尾 ? 表示可选，实际提交去掉标记，成对的 ?? 表示字面问号。标量用类型名表示，enum(a|b) 表示候选，类型间的 | 表示可接受的类型。= 后是固定值或默认值。对象按字段嵌套，数组显示一个元素的规格。有额外限制时 type 承载规格，其他键给出限制。业务输入只传实际值。原生 MCP 静态工具使用标准 JSON Schema。

固定值用单项 enum。必填字段省略时可由表单补入单项枚举值。需要参与者主动确认时，用显式业务操作记录决定。

definition 中 inputs 声明启动字段。空 inputs 契约允许自定输入。finish 定义最终交付字段，默认要求 result。需要原值交付时，finish 中每个自动字段只写 from。引用已声明的 input 或 flow 中指定 action 最近一次成功提交的 field，跨阶段同名操作的来源字段规格须相同。引用取实际校验后保存的值，包括默认值。最新操作缺少该字段时按 gaps 补正。多次修改或退回时，由流程保证重新核准后才能进入交付阶段。

~~~json
{"finish":{"订单":{"from":{"input":"订单号"}},"定稿":{"from":{"action":"批准","field":"稿件"}},"说明":{"type":"string","required":false}}}
~~~

核对 actions.finish.sources 中的值和来源 revision。超长时用 sources_ref 查询。只提交 fields 给出的手填项，全部自动取值时提交空对象。最终交付保存在 delivery，封存事件的 sources 保存来源修订。嵌套数组示例如下。

~~~json
{"amount":{"type":"integer","minimum":0},"lines":{"type":"array","items":{"type":"object","fields":{"text":{"type":"string"}}}}}
~~~

模型写入的单个字符串和键最多 1,024 个字符，输入和操作参数各限 4,096 个紧凑 JSON 字符，定义限 16,384 个字符。长文件由宿主保存并核对版本，提交相对路径。架构自己的文件或数据库由作者管理。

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

固定值用 `{"enum":["<唯一允许值>"]}`，保留值的实际类型。必填单选字段可由表单自动补齐。必须显式确认时单设操作。键和单串上限 1024 字符，实参、操作值各 4096，定义 16384。
