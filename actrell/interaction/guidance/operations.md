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

只传 template 中的对象，唯一顶层键为 {{intent}}。所有字段，包括 by、reason、version 和 basis，都放在该键内。authorized 为名单时，by 填名单中实际提出变更的人。

## form.actor

<授权人>

## form.obligation

创建填 name、reason。更新带 version。assign 填 works，satisfy 用 satisfy_templates 中该事项的模板，withdraw 填 basis。

## form.reviewer

<独立复核人>

## form.participant

<参与者>

## form.work_ref

<工作编号>

## work.independence

没有符合独立性要求的成员。按 W 编号核对分工，调整角色或重新安排工作。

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

排队成功，推进后领取。

## receipt.forms

已有类型直接填 template 的 objective，省略 submission。declared 领取后填值，bind 自动填。开放组织可自定 kind。长文由宿主写文件。

## receipt.role

角色已生效。工作顶层写 kind、objective、role，省略 by。独立复核用 review=true。

## receipt.claim

按每份工作的 template 提交，CLI 直接传字段，工具填 values。长文先写文件，只交路径。同版复用，缺材料查 R。

## receipt.blocked

核对 blockers。已领受阻工作解除原因后用原 claim 提交 control=resume。

## receipt.delivery

候选已失效。核对原因和版本，再按当前交付契约重新确认。

## receipt.rejected

核对 result.values.reason，超预算按 result_id 查原因。推进后按需修订。

## receipt.sealed

已封存只读。delivered_results 已逐项读回全部成果，直接答复。外部文件由宿主核对。

## receipt.partial

已封存只读。复用本会话同实例同版本的全文。只补查 result_refs 中缺全文或要求封存后重读的成果。

## receipt.offer

目标满足时直接 propose 交付，再 advance 封存。仍有任务可继续提议工作。

## cli.intro

发现架构和操作项目中的 Actrell 实例。

## cli.project

工作项目根目录，默认使用当前目录

## cli.config

查看用户目录、架构库、当前项目与存储后端

## cli.architectures

列出架构，指定名称时查看启动契约

## cli.instances

列出项目实例及修订号

## cli.activate

创建实例并返回上下文

## cli.definition

声明式运行定义，可传 - 读取标准输入

## cli.version

架构内容版本

## cli.context

查询摘要或引用详情

## cli.advance

检验完成条件并推进实例

## cli.propose

提议工作或正式变更

## cli.proposal

按 forms 中的 template 提交一份 JSON 对象。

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

## cli.trust

查看授权或按架构内容版本授予、撤销外部 Python 执行权限

## cli.compile

读取编译契约，或独立校验并登记候选

## cli.definitions

查看、比较、选择或导出运行定义

## cli.trials

列出隔离试跑，--remove 指定要清理的试跑编号

## cli.trial

在用户目录内隔离试跑，返回 t- 开头的实例编号

## cli.model

声明本次编译的宿主模型，仅用于来源记录

## cli.definition_id

仅本次使用指定编译版本

## definitions.guide

--ref ID 查看候选与启动模板，--diff ID1 ID2 比较。用 activate NAME JSON --definition-id ID --trial 试跑。选定默认版本用 --select ID --expected-revision 当前修订号。发布用 --export ID --output 目录，覆盖已有文件时加 --overwrite 旧编译ID。

## definitions.diff

对照原文核对新增必填输入、初始角色、固定类型和交付要求。effective_permissions 展示变更前后的实际授权，new_required_inputs 列出新增必填输入。用同一委托试跑，比较是否遗漏强制条件或限制了自主决策。

## cli.mcp

在当前项目启动本地 stdio MCP 服务，需要 Python 3.11+ 和 mcp==2.4.1
