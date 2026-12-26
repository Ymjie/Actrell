## field.definition.basis

逐字摘录关键依据，每项是原文子串

## field.definition.rules

含语义判断的协作与验收规则

## field.fields

字段名映射到规格，默认必填。type 用 string/integer/number/boolean/array/object/reference。数组用 items，对象用 fields 或 additionalProperties。候选值用 enum 数组。实际答案在领取后单独提交。

## field.definition.business

业务分区名到值规格，可声明 default 初值

## field.definition.permissions

正式变更名 → 布尔授权或获准的操作者姓名数组

## field.definition.approvals

需独立审批的正式变更名 → 审核角色名

## field.definition.open

允许自创工作类型

## field.definition.revoke_claims

角色修订时立即撤销旧领取，须重新安排

## field.definition.limits

工作类型 → 初始并发上限

## field.definition.parallel

并行上限或输入字段名，省略为不限

## field.definition.kinds

工作类型名 → 规格。review 由内核生成，禁止在此声明。materials 权限属于角色。

## field.definition.gaps

无法落实的强制规则，非空时阻止登记

## field.role.mutable

预置角色允许修改的属性，含 status

## field.role.kinds

允许执行的类型，省略为不限，独立复核类型为 review

## field.role.participants

输入数组的字段名，或成员姓名数组

## field.role.materials

允许引用的成果类型

## field.work_type.key

$participant 或必填字符串提交字段，按此唯一

## field.work_type.bind

自动填入并隐藏提交字段，来源为输入名、business/分区名、$participant 或 $work。人工选值和统计省略 bind

## field.completion.final

仅固定交付时指定工作类型，开放交付省略

## field.completion.exclusive

固定交付期间禁止追加工作

## field.completion.optional

允许在封存时结束的可选工作类型

## field.completion.requires

各需至少一份已采纳成果的前置工作类型

## field.completion.covers

原文要求逐项覆盖时，前置 kind 的 field 须覆盖 input 数组

## field.completion.references

要求引用成果时列出最终交付的引用数组字段名，内核生成契约

## field.work.materials

只填当前允许引用的成果编号，见 current_results。业务分区的值可通过 inputs 提供。

## field.work.depends_on

等待 W 完成、R 有效或 obligation/名称 已满足。处理事项用 assign 关联。

## field.meta.by

提议人

## field.meta.reason

变更理由

## field.meta.basis

作为依据的当前成果编号

## field.meta.version

更新已有对象时填写其当前版本

## field.resource.name

* 全局或工作类型名

## field.obligation.works

关联的 W 编号，可追加或改派

## field.obligation.results

满足事项的已采纳 R 编号

## field.obligation.judgment

仅按事项创建时的 submission 填写，未声明时省略。判断说明写在 reason。

## field.obligation.review

满足时要求独立判断

## field.business.schema

新分区的单个字段规格，省略时接受任意 JSON
