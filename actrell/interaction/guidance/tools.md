## tool.architectures

新委托只传完整 name（含库名/架构名）取启动模板，再 activate。

## tool.instances

缺实例编号时查找，已知直接 context。

## tool.context

压缩后传 instance_id 取 resume，交接加 memory_id。缺材料按 ref 查。

## tool.activate

name、inputs 启动，直接按 forms 提议。首次加 definition、version 先 check 再启动。

## tool.advance

排队或提交后推进。按 claimable 领取，正式 completed=true 核对交付。

## tool.propose

proposal 填模板。工作顶层 kind、objective，省略 work 和 by。变更的 by 放对象内。

## tool.claim

按 claimable 填 work_id、by。取得 works 中完整 claim 后交接或提交。

## tool.submit

按 claim 传 values。长文由宿主写文件，只交相对路径。控制用 control，block 附 reason。

## tool.memory

content 只写进度与路径。更新带 memory_id、version。接续用 context。

## tool.compile

单独编译候选时取契约，再带 definition 和 version 登记。首次执行用 activate。

## tool.definitions

管理候选，ref 查详情，diff 比较。普通复用从 architectures 启动。

## tool.trials

查找试跑编号，已知直接 context。
