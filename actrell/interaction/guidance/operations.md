## operation.work

按目标创建工作，submission 填新增字段规格

## operation.role

增设或修订角色，更新时带 version

## operation.work_type

登记或调整可复用的工作标准

## operation.business

写入正式业务分区，value 为完整新值

## operation.decision

记录或修订决定及其依据

## operation.resource

调整全局或指定工作类型的并行上限

## operation.obligation

登记必做事项、改派、判断或有据撤销

## operation.cancel

处置未领取工作，已领取用 submit --control cancel

## operation.delivery

选择当前已采纳成果并提供收尾依据

## operation.claim

领取工作

## operation.submit

提交及工作控制

## form.work

只将 template 的内容作为提议 JSON，顶层直接写 kind 和 objective。intent 是说明标签。已声明的角色和提交字段自动生效，submission 只放新增字段规格。用 claim --by 指定执行者，实际答案在领取后用 submit 提交。

## form.change

只传 template 中的对象，唯一顶层键为 {{intent}}。所有字段，包括 by、reason、version 和 basis，都放在该键内。

## form.obligation

创建填 name、reason。更新带 version。assign 填 works，satisfy 用 satisfy_templates 中该事项的模板，withdraw 填 basis。

## form.claim

claim ID --by 姓名 [--work W编号] [--limit 数量]

## form.submit

submit ID CLAIM 字段值JSON，按领取或 W 详情的 template 直接填写字段值。

## form.controls

--control block --reason 原因 | resume | release | cancel

## form.duties

<职责>

## form.reason

<变更理由>

## form.judgment

<判断依据>

## form.result

<当前成果编号>

## work.review

独立核验 {{ref}} · {{objective}}

## work.approval

审核 {{intent}} · {{name}}

## work.capacity

角色、类型或并行名额受限

## work.optional

架构允许在封存时结束可选工作

## change.adopted

新增采纳成果 {{ref}}

## change.rejected

审核退回 {{ref}}

## change.updated

{{ref}} 已变更

## change.stale

依据已失效

## change.registered

{{intent}} · {{name}}

## receipt.replay

历史回执，操作结果属于原修订。用 context 查询当前状态。

## receipt.queued

工作已排队。执行 advance ID，按就绪状态和可用名额领取。

## receipt.claim

按每份工作的 template 直接提交字段值，使用对应的完整 claim。

## receipt.blocked

按 blockers 中的工作编号查询详情，核对前置条件、资源或阻塞原因。

## receipt.delivery

候选已失效。核对原因和版本，再按当前交付契约重新确认。

## receipt.sealed

已封存。用 context ID --ref 成果编号 逐项取回 deliverables。

## cli.intro

发现架构和操作项目中的 Actrell 实例。

## cli.project

工作项目根目录，默认使用当前目录

## cli.config

查看项目的生效配置和存储后端

## cli.architectures

列出架构，指定名称时查看启动契约

## cli.instances

列出项目实例及修订号

## cli.activate

创建实例并返回上下文

## cli.definition

首次提取的定义，可传 - 读取标准输入

## cli.replace

以当前定义修订号重新登记

## cli.version

架构内容版本

## cli.context

查询摘要或引用详情

## cli.advance

检验完成条件并推进实例

## cli.propose

提议工作或正式变更

## cli.proposal

按 context ID --ref contracts/propose/意图名 返回的 template 提交一份 JSON 对象。

## cli.claim

领取工作，默认领取全部就绪工作

## cli.submit

按领取表单提交或管理工作

## cli.memory

通过独立标识读写 Markdown 记忆

## cli.check

预演写入

## cli.content

Markdown 内容，传 - 从标准输入读取

## cli.params

参数对象，传 - 从标准输入读取
