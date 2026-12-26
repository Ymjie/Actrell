## extraction.guide

从 original 提取可跨委托复用的定义。goal 写使命，basis 为原文连续子串数组（逐字含标点），rules 为原文规则数组。roles 和 kinds 均按名称映射到对象，预置角色必须填 duties。原文允许自主安排时设 open=true，允许增设角色时设 dynamic_roles=true，未来角色和工作留给实例。固定交付才设 completion.final，前置工作类型数组填 completion.requires。无法落实的硬性要求列入 gaps。能力索引已列常用配置。

## extraction.inputs

执行任务直接把填好的 definition_template 作为 definition，连同 version、inputs 交给 activate，先 check 再正式启动，首版自动登记。定义中声明字段规格如 {"inputs":{"objective":{"type":"string"}}}，实参如 {"objective":"本次委托"}。这里已含常用契约和能力说明。执行委托的下一步是 activate 预演，按原参数正式启动。

## extraction.command

activate {{name}} '本次输入JSON' --version {{version}} --definition '可复用定义JSON'

## extraction.reuse

activate {{name}} '本次输入JSON'

## extraction.inspect

architectures {{name}} --ref extraction

## compile.command

compile {{name}} --version {{version}} --definition '可复用定义JSON'

## compile.guide

这里已提供完整提取契约。按 contract 提取一份声明式 JSON，inputs 只写字段规格。不要把本次任务数据、执行步骤、未来分工写进定义。用 --check 预演，正式登记时去掉 --check，可附 --model 记录来源。每次登记只产生候选。

## definition.trial

activate {{name}} '本次输入JSON' --definition-id {{key}} --trial

## compile.saved

保存 definition_id。用 definitions NAME 比较候选，用 activate NAME 输入JSON --definition-id ID --trial 隔离试跑。默认版本由用户选定。

## definition.reuse

直接按 template 填 inputs 正式启动，使用当前定义。

## definition.repair

核对 diagnostics 中的来源和版本。损坏的候选可从备份恢复，精选版失配时可重新编译并选定本地版本。

## trust.guide

请用户核对来源、Python 文件与版本，取得用户明确授权后执行 trust {{name}} --version {{version}}。
