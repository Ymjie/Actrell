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

直接传 template 中的字段，kind 和 objective 位于顶层。普通工作在 claim --by 指定执行者。

## form.change

仅有一个顶层键 {{intent}}。所有字段，包括 by、reason、version 和 basis，都放在该键内。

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

## receipt.claim

按每份工作的 template 直接提交字段值，使用对应的完整 claim。

## receipt.blocked

按 blockers 中的工作编号查询详情，核对前置条件、资源或阻塞原因。

## receipt.delivery

候选已失效。核对原因和版本，再按当前交付契约重新确认。

## receipt.sealed

已封存。用 context ID --ref 成果编号 逐项取回 deliverables。
