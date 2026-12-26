# 运行契约

以 `architectures NAME` 的原文与基础契约为入口。`architectures NAME --ref extraction` 查看完整定义规格，`--ref 能力名` 查询可选规则。宿主提取 goal、原文子串数组 basis、语义规则数组 rules。按业务选择 inputs、roles、kinds、completion 以及允许的动态操作。开放探索可省略预设类型和最终类型。缺少强制保障时在 gaps 中明确记录，内核会拒绝登记。

## 数据字段

字段名映射到规格，默认必填，可设 required 为 false 或提供 default。description 说明语义，enum 限制候选值，anyOf 匹配一个候选规格。字段表拒绝未知参数和冲突重定义。

| type | 约束 |
| --- | --- |
| string | minLength、maxLength |
| integer、number | minimum、maximum |
| boolean、null | 布尔值或空值 |
| array | items、minItems、maxItems、uniqueItems |
| object | fields 字段表或 additionalProperties 值规格 |
| reference | 当前实例中有效且在材料范围内的已采纳成果编号 |

工作类型可用 `bind` 将提交字段映射到启动输入名、`$participant`、`$work` 或 `business/分区名`。业务分区在提议工作前登记，首次领取冻结版本，提交或复核时版本不符需重建工作。定义中声明为必填的业务分区须在交付前登记。

## 运行中的变更

`forms.意图名` 提供当前模板。将 template 的内容交给 propose。需要完整字段规格时用 RUN context ID --ref contracts/propose/意图名。普通工作直接提交字段，正式变更用单个意图名包裹。by 为宿主声明的逻辑参与者，默认 host。使用 reason 写理由，basis 列成果编号，更新带当前对象 version。permissions 指定布尔授权或姓名数组，approvals 指定独立判断角色。运行时按宿主提供的名字检查资格。涉及真实身份时由宿主核实。

| 意图 | 作用 |
|---|---|
| work | 单份工作，按需添加材料、依赖和提交契约 |
| role | 新增或按版本修改职责、成员、归属和状态。预置角色只可改 mutable 列出的属性 |
| work_type | 创建或修改可复用工作标准。与架构约束、角色及单份工作合并，第一次领取冻结 |
| business | 以完整 value 更新分区。首次可用 schema 固定值的结构 |
| decision | 保留正式决定及理由 |
| resource | 调整全局或按工作类型的并发名额。缩减名额时等待在途工作结束 |
| obligation | 登记、关联工作、判断或撤销事项。满足时引用有效成果，撤销须带理由和成果依据 |
| cancel | 取消未领取工作。已经领取时用 submit 的控制命令 |
| delivery | 开放交付时选择有效成果，填写收尾依据 |

例如运行中可登记一次后反复使用以下工作标准。

```json
{"work_type":{"name":"核算","reason":"统一单位","submission":{"明细":{"type":"array","items":{"type":"object","fields":{"年度":{"type":"integer"},"金额":{"type":"number"}}}},"来源":{"type":"reference"}}}}
```

审批期间按最新状态重验。工作取消或退回后保留事项，依据过期后需补充判断。首次领取后修订角色和类型只影响未来分配，架构可要求角色修订立即撤销旧领取。材料范围限定工作引用，宿主可查全局事实。

固定交付由指定类型采纳成果形成候选。开放交付由宿主选择成果。新增业务变更、成果采纳或核验退回会使旧候选失效。按当前版本重新提出交付。只有正式 advance 能封存，完成时核对 delivered_results，按 deliverables 补查缺失的成果。
