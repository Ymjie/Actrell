## capability.review

kinds.<类型>.review=true 强制独立复核；条件复核只填 reviewer 角色，提议具体工作时设 review=true。

## capability.identity

kinds.<类型>.key 指向必填字符串提交字段或 $participant；允许新成果替换旧版时加 replace=true。

## capability.coverage

逐项覆盖使用 completion.covers 数组，每项 {"kind":"前置类型","field":"提交字段","input":"数组输入名"}。

## capability.references

固定交付要求引用时，用 completion.references 列出引用数组字段名，内核自动生成 reference 数组。

## capability.capacity

parallel 为并发数或输入名，limits 按工作类型限制，ceiling 为硬上限。允许调整时设 permissions.resource=true。

## capability.roles

roles.<名称> 的 participants 为姓名数组或输入数组名，一人也用数组。kinds 限制执行类型，materials 限制成果类型。

## capability.organization

dynamic_roles=true 允许增设角色，预置角色用 mutable 列出可改属性；revoke_claims=true 修订时撤销旧领取。

## capability.authority

permissions 仅支持 business、decision、work_type、role、resource、obligation、withdraw、delivery，值为布尔值或姓名数组，如 {"role":["负责人"]}。普通工作由 open、角色和类型约束。approvals 按变更名指定审核角色。

## capability.obligation

开放实例可登记、改派、判断、撤销必做事项。permissions.withdraw=false 禁止撤销。

## capability.dependencies

工作提议用 depends_on 引用 W、R 或 obligation/名称，依赖满足后可领取。
