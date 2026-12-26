# 数据契约

每个字段用对象声明。type 可取 string、integer、number、boolean、array、object、null 或 reference。省略类型允许任意有限 JSON 值。默认必填，选填设 required=false，default 提供默认值。支持 enum、anyOf、description、minimum、maximum、minLength、maxLength、minItems、maxItems 和 uniqueItems。嵌套数组用 items，对象用 fields 或 additionalProperties。

definition 中 inputs 声明启动字段。空 inputs 契约允许自定输入。finish 定义最终交付字段，默认要求 result。team 模式按团队的交付条件确认。reference 在团队中指当前有效成果，业务数据可按架构自行校验。

~~~json
{"amount":{"type":"integer","minimum":0},"lines":{"type":"array","items":{"type":"object","fields":{"text":{"type":"string"}}}}}
~~~

模型写入的单个字符串和键最多 1,024 个字符，输入和操作参数各限 4,096 个紧凑 JSON 字符，定义限 16,384 个字符。长文件由宿主保存并核对版本，提交相对路径。架构自己的文件或数据库由作者管理。
