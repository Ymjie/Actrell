# 数据契约

启动时 inputs 描述输入规格，open=true 时可自由组织输入。每个 actions 项通过 fields 描述值的结构，purpose、context、guidance、independent 按业务需要出现。超出摘要预算时，ref 或 context_ref 指向完整操作。将引用原样交给 read 的 ref 获取单项详情。

字段名末尾 ? 表示可选，实际提交去掉标记，成对的 ?? 表示字面问号。标量用类型名表示，enum(a|b) 表示候选，类型间的 | 表示可接受的类型。= 后是固定值或默认值。对象按字段嵌套，数组显示一个元素的规格。有额外限制时 type 承载规格，其他键给出限制。业务输入只传实际值。原生 MCP 静态工具使用标准 JSON Schema。

每个字段用对象声明。type 可取 string、integer、number、boolean、array、object 或 null。省略类型允许任意有限 JSON 值。默认必填，选填设 required=false，default 提供默认值。支持 enum、anyOf、description、minimum、maximum、minLength、maxLength、minItems、maxItems 和 uniqueItems。嵌套数组用 items，对象用 fields 或 additionalProperties。

definition 中 inputs 声明启动字段。空 inputs 契约允许自定输入。finish 定义最终交付字段，默认要求 result。业务引用由架构自行校验。

~~~json
{"amount":{"type":"integer","minimum":0},"lines":{"type":"array","items":{"type":"object","fields":{"text":{"type":"string"}}}}}
~~~

模型写入的单个字符串和键最多 1,024 个字符，输入和操作参数各限 4,096 个紧凑 JSON 字符，定义限 16,384 个字符。长文件由宿主保存并核对版本，提交相对路径。架构自己的文件或数据库由作者管理。
