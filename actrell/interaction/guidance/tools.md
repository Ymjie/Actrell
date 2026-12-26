## tool.architectures

已知 name 直接传，返回原文、启动模板及首次定义指导。仅缺复杂约束时用 ref=extraction。省略 name 列表。

## tool.instances

缺少 instance_id 时查找项目实例。已知编号直接 context。

## tool.context

用 instance_id 接续，附 memory_id 一次取回记忆和 resume。仅缺详情时传 ref 展开 W/R/H、分区或契约。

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

按 name 查候选。ref 取候选详情，diff 传两个编号比较。日常启动用 architectures 读取当前版。

## tool.trials

列出隔离试跑。已知试跑编号直接以 instance_id 接续。
