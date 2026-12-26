## extraction.guide

先独立阅读 original。提取可供下次不同委托复用的组织定义。goal 写组织的通用使命，basis 逐条摘录原文子串，rules 只收录原文规定的规则。把本次主题、人员姓名、数值及任务材料放在启动实参中，对应的类型在 inputs 声明。核对换一个任务能否原样复用定义。

原文留给运行中决定的角色、工作类型、工作数量和交付形式，留到实例里用 propose 创建。开放探索设 open=true，允许增设角色设 dynamic_roles=true。仅在原文明令限制时填写角色的 kinds。固定交付才设 completion.final。按需查看 capabilities，无法落实的硬性要求列入 gaps。人工选择或计算的值留给提交者填写，直接复制已知原值才用 bind。按人唯一且可替换时，在对应类型写 `{"key":"$participant","replace":true}`，用单引号保护 JSON 中的 $ 字符。

## extraction.inputs

先拟定 --definition 中的 inputs 字段表，再按相同键名填写名称后的实参对象。例如本次委托只有自由目标，可在定义中写 `{"inputs":{"objective":{"type":"string"}}}`，实参填 `{"objective":"本次用户目标"}`。示例字段按原文自行命名。启动可加 --check 预演。--request-id 用于已有实例的写入。

## extraction.command

activate {{name}} '本次输入JSON' --version {{version}} --definition '可复用定义JSON'

## extraction.reuse

activate {{name}} '本次输入JSON'

## extraction.inspect

architectures {{name}} --ref extraction
