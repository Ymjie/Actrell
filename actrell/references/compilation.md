# 编译、试跑与选版

只有文本时，start NAME 输入JSON 自动保存按原文执行的轻量定义。需要确定性字段、权限或组织规则时，由宿主根据原文提取可复用声明。仅把每次委托的具体数据填入 inputs 实参。

1. 用 start NAME 取得 original 和 version。保持开放部分由模型运行时决定。goal 是使命，rules 是规则数组，basis 逐字引用原文连续片段。gaps 记录未落实要求，补齐后才能登记。inputs 和 finish 各为[字段规格](contracts.md)。records 默认开启。settings 存架构配置。
2. 明确需要团队才附 team 对象。roles 按名字给 duties，participants 为姓名数组或输入字段名。dynamic_roles 允许增设，open 允许新工作类型。kinds 按类型名声明 role、submission、review、distinct、reviewer、key、replace、bind。parallel 可为数量或输入名，limits 限定各类型数量。permissions 将 role、work_type、business、resource、decision、obligation、withdraw 或 delivery 映射为布尔或姓名数组。仅限制操作者用 permissions。成果复核用 review，另需独立审批才加 approvals，把操作名映射为审批角色名，审批人与提议人必须不同。团队交付由 team.completion 控制，省略顶层 finish。completion 可配 requires 前置类型、covers 逐项覆盖、final 固定类型、references 引用字段名。操作见[团队](team.md)。
3. 首版用 start NAME '输入JSON' --version VERSION --definition '定义JSON' --check 预演，成功后去掉 --check 正式启动。工具参数为 name、inputs、version、definition 和 check。已选版本用 start NAME '输入JSON' 直接复用。

定义示例

~~~json
{"goal":"核算本次委托","inputs":{"objective":{"type":"string"}},"team":{"roles":{"组长":{"duties":"组织与交付"}},"open":true,"dynamic_roles":true,"permissions":{"role":["组长"],"delivery":["组长"]}}}
~~~

## 候选管理

- RUN compile NAME 显示原文和提取契约。附 --version VERSION --definition JSON 登记候选，可带 --model MODEL 或 --check。
- RUN definitions NAME 列出候选，--ref ID 查详情，--diff ID1 ID2 比较，--select ID --expected-revision REV 选版，--export ID --output DIR 导出精选定义。覆盖已有导出时提供 --overwrite OLD_ID。
- RUN start NAME '输入JSON' --definition-id ID --trial 在隔离目录试跑。RUN trials 列举，--remove ID 删除指定试跑。试跑可用同一用户目录跨项目接续。
- 新实例依次采用显式定义、选定版、精选版或原文。内容变化后重新编译并核对授权。编译来源及选版历史在用户目录，所有已启动实例使用固定快照。
