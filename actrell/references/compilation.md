# 编译、试跑与选版

仅需原文时，正式 start 自动保存轻量定义。使用 `RUN start --json '{"name":"库名/名称"}'` 获取原文和版本。宿主按需提取可复用定义，把本次委托数据留给 inputs 实参。

goal 是使命，rules 是执行指引数组，basis 逐字引用原文连续片段，gaps 记录未落实要求，补齐后才能登记。inputs 和 finish 各为[字段规格](contracts.md)。records 默认开启。settings 存架构配置。

## 候选管理

- RUN compile NAME 显示原文和提取契约。附 --version VERSION --definition JSON 登记候选，可带 --model MODEL 或 --check。
- RUN definitions NAME 列出候选，--ref ID 查详情，--diff ID1 ID2 比较，--select ID --expected-revision REV 选版，--export ID --output DIR 导出精选定义。覆盖已有导出时提供 --overwrite OLD_ID。
- `RUN start --json '{"name":"库名/名称","definition_id":"ID","inputs":{},"trial":true}'` 在隔离目录试跑。RUN trials 列举，--remove ID 删除指定试跑。试跑可用同一用户目录跨项目接续。
- 新实例依次采用显式定义、选定版、精选版或原文。内容变化后重新编译并核对授权。编译来源及选版历史在用户目录，所有已启动实例使用固定快照。
