## tool.architectures

列出架构，提供 name 读取原文、启动模板与 input_schema。ref 可取 original、extraction 或单项能力名。

## tool.instances

查找当前业务项目的实例和修订号，凭 instance_id 接续。

## tool.context

接续或查看状态。ref 填 operations 中的完整契约引用、分区名或 W/R/H 编号。memory_id 同时读取交接记忆。

## tool.activate

用架构 name 和本次 inputs 启动。已有定义直接复用，首次提取另传 definition 和 version。check 预演，trial 独立试跑。

## tool.advance

推进队列并核验交付。仅正式调用返回 completed=true 才封存，按 deliverables 逐项读取成果。

## tool.propose

把契约 template 的内容放入 proposal。普通工作直接填 kind、objective，正式变更用意图名单键包裹。排队后先 advance。

## tool.claim

按 by 领取就绪工作，work_id 或 limit 可缩小范围。返回每份工作的 claim、要求和提交模板。

## tool.submit

按领取模板将字段值直接放入 values，claim 填完整领取标识。控制工作时改填 control，block 需 reason。

## tool.memory

封存前用 content 新建 Markdown 记忆，封存后只读。给 memory_id 读取，更新时另传当前 version 和全文。业务决定用 propose。

## tool.compile

只给 name 获取原文与编译契约，带 definition 和 version 校验并登记候选。check 仅预演，model 记录编译来源。

## tool.definitions

列出候选及选版历史，ref 填完整定义编号查看详情，diff 填两个编号比较定义。

## tool.trials

查找隔离试跑及其结果，凭 instance_id 接续。
