## payload.too_large

数据超限，{{actual}} 字符，上限 {{limit}}。

宿主先把长内容写到业务项目文件，在契约允许的字段只填版本化相对路径和短说明。勿拆成多次写入。契约要求正文时先调整工作契约。

## permission.unknown

permissions 中的 {{unknown}} 无效。可用键为 {{allowed}}。

权限值填布尔值或姓名数组。普通工作通过 open、角色和类型约束，单项复核在工作里设 review=true。

## definition.basis

依据与架构原文不符。

从 original 逐字复制一段连续原文到该位置。

## binding.input

缺少自动绑定所需的输入 {{source}}。

## obligation.basis

撤销缺少依据。

用 basis 引用至少一个支持撤销的有效成果。

## obligation.results

缺少判断所依据的成果。

将支持判断的有效成果编号放入 results 数组。

## delivery.version

交付候选当前版本为 {{current}}。

核对候选与变更后，使用最新交付模板。首次登记省略 version。

## memory.content

缺少记忆内容。

新建或更新需提供 --content，读取只需实例与记忆编号。

## memory.initial

新记忆由内核分配版本。

新建时省略 --version，更新时提供记忆编号和当前版本。

## memory.version

记忆 {{ref}} 当前为第 {{current}} 版。

用 memory ID {{ref}} 重读，合并变更后带 --version {{current}} 与 --content 提交全文。

## hint.parameters

按契约和 template 修正指定字段。

## hint.permission

核对授权、成员资格和独立性要求。

## request.contract_conflict

字段已由工作类型或角色声明。

直接用修正后的 template 重提，submission 仅加新字段。领取后按冻结模板填值。

## hint.contract_conflict

保留强制字段的规格，补充本次新增字段。

## hint.revision_conflict

读取当前版本，核对变更后重新提出。

## hint.stale_reference

从 context 核对当前有效的成果引用及材料范围，必要时取消旧工作后重建。

## hint.judgment

核对原文和缺失的保障，必要时由作者补充约束。

## hint.unavailable

查询 context 中的 blockers、gaps 和 operations。

## hint.request_conflict

同一请求键仅可重放相同参数。

## hint.business_constraint

根据架构约束修正，失败的提交可用原领取重试。

## obligation.judgment_not_declared

该事项没有定义额外的判断字段。

省略 judgment。将判断依据写入 reason，通过 results 引用支持结论的成果。

## dependency.cycle

形成循环依赖 {{ref}}。

用 assign 关联处理事项的工作。若工作正等待该事项，取消并移除该依赖后重新安排。

## claim.expired

领取标识不存在或已失效。

用 context ID --ref W编号 核对当前工作状态和完整 claim。

## claim.unavailable

{{ref}} 状态为 {{status}}，可用名额 {{slots}}。

先 advance，核对 blockers 和成员资格。

## role.binding

类型 {{kind}} 要求 {{key}}={{expected}}。

省略该字段即可自动绑定。

## role.members

成员绑定需要姓名数组。

填写姓名数组或绑定数组输入字段，固定一人也用单元素数组。

## proposal.shape

提议结构错误。

直接按修正后的 template 传一份提议。普通工作直接填 kind、objective，去掉 work 和 by，独立复核用 review=true。正式变更用一个意图名包裹全部字段。

## activation.definition

运行定义缺失或位置错误。

将含 goal、basis、rules 的定义放入 --definition，位置参数只填写本次输入。

## activation.inputs

启动输入包含未声明字段。

按当前定义的 input_schema 和 template 填本次实参。首次编译时核对 definition.inputs 是否声明了对应字段。

## architecture.ref

未知的架构资料。

原文用 --ref original，完整契约用 --ref extraction，单项能力用 --ref 加 capabilities 中的键。

## context.ref

引用不存在。

用 context ID 读取 operations，复制其中的完整键作为 --ref 参数。记录详情用分区名/记录名或 W、R、H 编号查询。

## field.type

需要 {{expected}}，收到 {{actual}}。

## field.required

缺少必填字段。

## field.unknown

未知字段，可填写 {{allowed}}。

## field.enum

合法值为 {{expected}}。

## field.bound

{{bound}} 要求 {{expected}}，收到 {{actual}}。

## binding.type

无法将 {{source}} 原值填入 {{target}}。

需要人工选值或计算时移除绑定。

## binding.missing

缺少绑定的业务分区。

先登记指定的业务分区。

## binding.stale

业务分区已更新。

取消旧工作并重新安排。

## final.references

引用必须是非空 reference 数组。

可省略该字段规格，由内核生成。

## proposal.inspect

context {{instance}} --ref contracts/propose/{{intent}}

## context.inspect

context {{instance}}

## claim.inspect

context {{instance}} --ref {{ref}}

## reference.stale

引用 {{ref}} 已失效或不在当前材料范围。

## gap.result

缺少成果 {{kind}}

## gap.coverage

尚未覆盖 {{value}}

## gap.active

尚有工作未结束

## gap.business

缺少 {{ref}}

## gap.final

缺少最终交付 {{kind}}

## gap.delivery

请选择成果并提出 delivery

## gap.stale

交付成果已失效

## gap.obligation

{{ref}} · {{status}}

## gap.business_rule

{{message}}

## gap.type

类型 {{kind}} 当前不可用

## gap.role

角色 {{role}} 当前不可用

## gap.exclusive

独占工作执行中

## change.constraint

完成检查仍有缺口 {{gaps}}

## work.suspended

{{ref}} 处于受阻状态。

解决阻塞原因后用原领取执行 submit --control resume。

## review.stale

复核期间 {{ref}} 的前一版本已变化。

退回复核并按最新成果重新安排。

## proposal.single

仅保留一个顶层键 {{intent}}，将变更理由、版本和提议人放在该对象内。

## work.blocked

尚有前置条件待满足 {{gaps}}

## receipt.resume

按 resume.claim 和 template 提交，受阻先解除原因再 resume。多份在途按 resume_choices 查 W。长材料由宿主按路径分段读取。

## activation.gaps

尚未落实的强制要求 {{gaps}}

## storage.version

存储格式不匹配，当前 {{actual}}，需要 {{expected}}。

新项目请使用独立的存储路径。

## architecture.ambiguous

架构 {{ref}} 有多个来源。

请选择限定名称 {{choices}}。

## architecture.missing

找不到架构 {{ref}}。

用 architectures 查询 qualified_name，按 activate 限定名 '本次输入JSON' 调用。业务目标写在输入中。试跑时把 --definition-id ID --trial 放在输入后。

## architecture.trust_required

架构 {{ref}} 的这个版本需要用户授权才能执行 Python。

## definition.conflict

{{ref}} 的默认选择已变化，当前为 {{current}}，修订号 {{revision}}。

用 definitions 查看最新选择和候选 {{candidate}}，核对后按最新修订号选择。

## definition.missing

找不到当前原文及契约对应的编译版本 {{ref}}。

用 definitions NAME 核对完整 definition_id。

## definition.stale

精选定义与架构内容版本 {{expected}} 不匹配。

用 compile 重新编译并选择，或替换为匹配的精选文件。

## definition.invalid

编译产物 {{ref}} 无效。

核对来源和文件内容，恢复有效的编译产物。

## definition.contract

精选版所需的内核契约与当前契约 {{expected}} 不匹配。

按当前编译契约重新生成。

## definition.overwrite

目标目录已有精选文件，当前 ID 为 {{current}}。

核对文件后用 --overwrite 加旧 ID 显式覆盖，或选择空目录。

## trial.missing

试跑 {{ref}} 不存在。

用 trials 查看当前用户的可接续试跑。

## instance.sealed

实例已在修订 {{current}} 封存，记忆和工作均只读。

通过 context 读取 deliverables，按成果编号逐项取回。

## hint.cli

用对应子命令的 --help 核对参数名称、类型和顺序。
