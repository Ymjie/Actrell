# 定义与提交契约

`architectures NAME` 首次返回的 extraction 就是定义的字段表。提交字段名到字段规格的映射，如 `{"count":{"type":"integer","minimum":1}}`。具名字段默认必填，可设 required 为 false 或给出 default。每层均可写 description。嵌套对象的 fields 是字段表，数组的 items 是单个规格。动态字典用 additionalProperties 指定值规格。enum 给出允许值，anyOf 给出候选规格列表，匹配其中之一即可。字段表拒绝未知参数、重复 JSON 键、非有限数和冲突声明。

| type | 约束 |
| --- | --- |
| string | minLength、maxLength |
| integer、number | minimum、maximum |
| boolean、null | JSON 布尔值或空值 |
| array | items、minItems、maxItems、uniqueItems |
| object | fields 或 additionalProperties |
| reference | 当前实例已采纳且在材料范围内的 R 编号 |

## 从原文到运行定义

- goal 是目标字符串，basis 为逐字摘录数组，rules 为协作和语义要求数组。三者必填。gaps 记录无法落实的硬性要求，非空时拒绝登记。inputs 描述启动字段。parallel 为正整数或正整数输入字段名，默认不限。
- roles 按角色名保存 duties 字符串，可选 kinds（允许执行的类型数组）、participants（姓名数组或输入字段名）、materials（允许引用的成果类型数组）、requirements 数组、submission 字段表。省略角色可直接使用无角色工作。dynamic_roles 允许新增角色，调整时在 role 对象携带当前 version 及完整新定义。预置角色固定。首次领取冻结角色和提交字段，释放后保留冻结版本。
- kinds 的键是工作类型名。每项可写 role、requirements、acceptance、submission、review、reviewer。review 为 true 时强制独立复核；reviewer 指明复核角色，其允许类型须含保留类型 review。work 的 review 也可主动设为 true。open 为 true 时允许新增工作类型。工作提议与角色的额外字段只能补充基础契约。材料范围限制工作引用；宿主作为主控者可查询整个实例。
- kind 的 bind 将提交字段映射到启动参数名称、`$participant` 或 `$work`，直接复制原值并从领取模板中移除。内核登记前核对类型并在启动时校验绑定值。需要选择或计算的提交字段保留给执行者填写。key 可指定必填字符串提交字段或 `$participant`，同类型按键唯一，replace 为 true 时后一次采纳替代前次。结果携带 version、replaces 和不可复用的编号。过期结果可查历史。用新版成果重建依赖工作。
- completion.final 是必填的最终类型。completion.requires 为前置类型数组，每种至少采纳一份。completion.covers 形如 `[{"kind":"answer","field":"question","input":"questions"}]`，前置类型提交字段的值须覆盖输入数组。存在数组输入时要显式判定 covers。completion.references 列出最终工作必须填写的成果引用数组字段名，内核为每个字段生成至少一个 reference 的数组契约。有前置要求时须显式判定 references。无对应义务填空数组。最终工作须等其他工作结束。进入最终工作后要调整规划，先取消该工作。后续采纳新的前置成果将要求重新交付。

## 自创工作示例

```json
{"kind":"audit","objective":"核对逐年金额","materials":["R1"],"submission":{"rows":{"type":"array","minItems":1,"items":{"type":"object","fields":{"year":{"type":"integer"},"amount":{"type":"number"}}}},"basis":{"type":"reference"}},"acceptance":["逐年核对材料中的金额"],"review":true}
```

领取时按 template 填写字段。引用和嵌套路径出错时用 errors 修正，例如 `rows[0].amount`。自然语言验收由执行者核对，复核者以独立回执记录判断。
