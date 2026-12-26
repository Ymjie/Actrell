## tool.architectures

执行新委托的首选入口。传 name 直接取得原文和启动模板，随后 activate。只有未知名称才列目录。

## tool.instances

缺少 instance_id 时查找项目实例。已知编号直接 context。

## tool.context

接续传 instance_id 和可选 memory_id。当前回执缺少必要信息时才传 ref 补查。启动已返回状态，forms 可直接填。

## tool.activate

name、inputs 正式启动并返回当前状态。首次同传 definition、version，先 check 再正式启动自动登记。trial 隔离试跑。

## tool.advance

排队或提交后推进，按 claimable 领取、forms 变更。正式 completed=true 时用 delivered_results 交付。

## tool.propose

proposal 填 forms 模板。工作直接填 kind、objective，可附 role、submission 字段表、review 布尔值。变更用意图名包裹。

## tool.claim

按 claimable 填 by 和 work_id 领取。取得 works 中完整 claim 才能交接或提交。复核材料见 material_results。

## tool.submit

按领取模板传完整 claim 和 values。按 outcome、next 继续。控制改传 control，block 另填 reason。

## tool.memory

封存前用 content 保存交接说明，返回 memory_id。更新另传编号与 version。接续直接用 context 加 memory_id。

## tool.compile

单独制作候选。传 name 取得完整契约，再带 definition、version 校验登记。首次执行直接用 activate 内联编译。

## tool.definitions

用于候选管理。ref 取候选详情，diff 比较两个编号。复用已有定义直接 architectures(name) 再 activate。

## tool.trials

列出隔离试跑。已知试跑编号直接以 instance_id 接续。
