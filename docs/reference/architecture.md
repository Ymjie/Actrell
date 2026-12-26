# 架构契约

项目开发以随包[内核手册](../../actrell/references/authoring.md)为准。代码定义确定性状态、参数、约束、调度和完成条件。宿主 LLM 提出具体目标，设计附加交付字段、完成语义判断并提交实际结果。

## 开发入口

- `initial_state` 及 `input_fields` 形成启动契约。`context` 提供面向当前决策的摘要，`references` 注册业务详情。`validate` 检查业务状态。
- `proposals` 描述当前可创建的工作。`prepare` 可初始化关联对象。`advance` 选择就绪工作、按稳定键提供固定表单。`current` 检查工作是否仍然有效，`visible` 控制成果公开。
- `receive` 采纳已通过的结果，`rejected` 可处理退回。`completion` 返回交付对象时由运行时确认并封存。大模型的 Markdown 记忆由单独的版本管理。
- `@action` 是架构内部的可复用处理函数，开发者可按签名生成表单、绑定字段并进行状态条件检查。普通使用者通过 `claim` 获得当前表单，通过 `submit` 填写。

## 复用已有架构

父架构通过 `Composition` 与 `Part` 复用独立初始化的业务分区。导出、裁剪、别名和条件决定父级能调用的处理函数。父级负责编排和最终验收。参见[组合手册](../../actrell/references/composition.md)、[跨分区交付审批](../../actrell/references/examples/full-stack-release-approval.md)和[回归用例](../../tests/cases/test_composition.py)。

## 发布与维护

新增通用规则优先验证多个独立使用场景。每个原子声明 `state_contract`、`guarantees` 和 `examples`。内置架构声明 `used_atoms`、`authoring` 和实际版本。运行 `python3.12 -B -m tools.render_references` 刷新签名、依赖和目录，手工维护模块页的使用边界。
