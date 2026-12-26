## extraction.guide

按原文提取可复用定义，必填 goal、basis 原文逐字子串数组和 rules 字符串数组。只把当前具体值放入启动输入。原文未指定的角色、工作类型和交付形式留到实例运行时决定，省略 roles、kinds、completion。开放探索用 open=true，允许增设角色用 dynamic_roles=true。只在原文明令限定角色能力时填写角色的 kinds。固定交付才设 completion.final。按原文选择 capabilities，核对可选场景和授权。无法执行的硬性要求列入 gaps。默认按人填写字段，选择或计算的值必须可填写。仅复制已知原值时用 bind。

## extraction.inputs

位置参数只填写 inputs 声明的键和值。未声明输入时传 {}。--definition 单独传完整定义。

## extraction.command

activate {{name}} '输入JSON' --version {{version}} --definition '定义JSON'

## extraction.reuse

activate {{name}} '输入JSON'

## extraction.inspect

architectures {{name}} --ref extraction
