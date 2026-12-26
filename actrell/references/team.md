# 可选团队能力

定义中的 team 启用组织、工作及验收。按当前 actions 填写，以下示例直接用作 values。需要额外字段时再用 read {"instance_id":"ID","ref":"action/操作名"}。工作类型见 team.kinds，当前成果见 team.current。

## 分工

- role 增设角色，填 name、duties、可选 participants（姓名数组）。更新带 version，预置角色只能调整 mutable 中列出的属性。有多个获准参与者才选择 participant。角色和业务身份分别填写。
- assign 填 kind 和 objective，按需加 role、participant、submission、materials（R 编号数组）、depends_on（W、R、obligation/名称数组）。submission 直接用字段名映射到[字段规格](contracts.md)，例如 {"amount":{"type":"integer"}}。已有类型和角色的字段自动合并。
- 需要另一人复核时设 review=true、distinct=true，在 take/W2 填复核人的 participant。仅当架构限定复核角色时加 reviewer，值取 team.roles 中可复核的角色名。
- 按回执的 optional 选择额外字段。分工默认在有空位且人选明确时直接领取。只排队用 start=false。依赖满足后出现 take/W1，按表单选择成员。提交和控制使用本次领取的 claim。

~~~json
{"name":"会计","duties":"核对金额","participants":["陈"]}
~~~

~~~json
{"kind":"核对","objective":"计算余额","role":"会计","review":true,"distinct":true,"submission":{"amount":{"type":"integer"}}}
~~~

## 执行与交付

- 复制 actions 中 submit/W1 的固定值，按同名 fill 补全 {"claim":"…","values":{…}}，完整对象传作工具 values。control/W1 支持 block（附 reason）、resume、release、cancel。排队中的工作用 cancel，填 work 和 reason。
- 复核时从原始材料独立求解，再比对同版成果。算术可用计算工具或逆运算复验，把检验式写入 reason。发现矛盾填 approved=false 并重做，通过才填 true。依据见 team.active 和刚提交的 result，缺全文按 R 编号读取。
- 用 finish 选择已采纳的 results 数组及 rationale。需审批时先用 delivery 提议。固定最终类型或已批准的候选按 finish 空模板确认。封存回执中有 results 但缺 values 时按编号读回。

## 正式变更

work_type 维护工作标准，resource 调整并发，business 版本化替换分区，decision 登记判断。obligation 首次填 name、reason，后续带 version 和 action，assign 关联 works，satisfy 提交 results 与可选 judgment，withdraw 附 basis。basis 仅填 team.current 中已采纳的 R 编号。变更字段平铺，权限名单和审批按架构执行。

read 的 ref 用 team 查看团队摘要，delivery 查看交付条件。可用 W、R、H 编号或 works、results、history、business、decisions、roles、work_types、resources、obligations 分页展开。首次领取冻结职责、材料和业务绑定版本。被替换的成果会使依赖它的结论失效。引用过期时重新核对并安排修订。
