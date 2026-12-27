# 数据契约

启动、操作和纠错共用表单。inputs、actions 下的操作对象、template 分别是三种场景的填写底稿。fill 标明待补字段，optional 列出选填名。类型字符串是类型要求，enum 列出候选，anyOf 列出可接受的规格。单值枚举直接写入底稿。带有 items 的数组按每个元素的规格填写，fields 声明嵌套对象。open=true 的启动表单允许自由输入。

shapes 提供可选复合字段的结构速览。嵌套键末的 ? 标记选填，提交时去掉标记。完整规格见对应 action/ 引用。

每个字段用对象声明。type 可取 string、integer、number、boolean、array、object 或 null。省略类型允许任意有限 JSON 值。默认必填，选填设 required=false，default 提供默认值。支持 enum、anyOf、description、minimum、maximum、minLength、maxLength、minItems、maxItems 和 uniqueItems。嵌套数组用 items，对象用 fields 或 additionalProperties。

definition 中 inputs 声明启动字段。空 inputs 契约允许自定输入。finish 定义最终交付字段，默认要求 result。业务引用由架构自行校验。

~~~json
{"amount":{"type":"integer","minimum":0},"lines":{"type":"array","items":{"type":"object","fields":{"text":{"type":"string"}}}}}
~~~

模型写入的单个字符串和键最多 1,024 个字符，输入和操作参数各限 4,096 个紧凑 JSON 字符，定义限 16,384 个字符。长文件由宿主保存并核对版本，提交相对路径。架构自己的文件或数据库由作者管理。
