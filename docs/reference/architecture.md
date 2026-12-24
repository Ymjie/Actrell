# 内置架构

[文档首页](../README.md) · [运行时接口](runtime.md) · [委派与接班](cli.md#委派与接单)

## 从哪里读代码

每个架构是一个 Python 包。打开包里的 `workflow.py` 可以看到命令表、角色权限、阶段初始状态和执行函数。`__init__.py` 提供显示信息、宿主要求和角色指南路径。三个包由一张静态字典映射到命令行名称。[架构入口](../../architectures/__init__.py)

| 架构 | 实施和验收 | 入口 |
| --- | --- | --- |
| `solo` | 主会话登记原件、发布成果、填写依据、核对签收并完成。 | [单会话流程](../../architectures/solo/workflow.py) |
| `delegated-work` | 主会话组织分工。实施成员发布，直接上级采纳，验收只接受本阶段已采纳的实施成果。 | [委派流程](../../architectures/delegated_work/workflow.py) · [交付归属](../../architectures/delegated_work/review.py) |
| `shared-work` | 主会话可以发布，至少采纳一名实施成员的有效交接。实施成员可使用工作板，访问事实表需要可写委派。未完成认领或未决异议阻止验收。 | [共享流程](../../architectures/shared_work/workflow.py) · [验收条件](../../architectures/shared_work/review.py) |

## 命令和权限

`trellis --help` 列出项目级入口。带上 `--work ID` 后，运行时读取工作项的当前阶段，CLI 按该阶段架构的 `commands` 表生成解析器。`board --stage s1` 读取 s1 架构的命令和私有状态，适用于当前已切换至其他架构的工作项。[命令行入口](../../cli/__init__.py) · [命令边界测试](../../tests/test_cli_schema.py)

命令表的每一项直接关联处理函数。以下片段来自共享工作流程的命令定义方式。

```python
"board": Command("read", board.run, {"since": Field("int")}, history=True),
"claim": Command("write", board.run, {"item": REQUIRED}),
"publish": standard.PUBLISH,
```

`Command` 定义读写模式、字段和执行选项。公共只读命令可以标记为 `public`，例如 `status` 和 `artifacts`。其余动作要列入角色的 `permissions`。`guard` 可根据容量、可写范围等当前条件限制动作。`context` 和 `describe()` 返回当前参与者可以使用的动作及缺少的参数。执行时再次核对身份、状态、宿主限制和输入版本。[参数校验](../../lib/commands.py) · [权限](../../lib/access.py)

参数定义与处理函数放在一起。`Field` 声明类型、取值、必填、重复、依赖（`requires`）和互斥（`excludes`）。`Command.require_any` 指定至少提供一项的字段组。`Command.targets` 按当前状态给出目标及其需要补充的参数。例如上级已有原始回复时，交接提示会要求选择一轮回复。执行时还要验证回复归属和当前会话。[团队命令](../../lib/team_commands.py) · [复核参数](../../architectures/_shared/review.py)

## 角色与指引

完整 `context` 和 `activate` 返回当前角色的 `instructions`。角色文件只写该角色的稳定职责。`guidance` 由架构按当前权限和任务进度生成，简版 `context --brief` 省略角色正文。`actions` 和 `missing` 分别给出可用动作及需要补充的参数。可登记证据时才提供 `acceptance` 条件。

架构给出动作名和已知的 `params`，例如 `{"action":"delegate","params":{"role":"member"}}`。Python 调用方通过 `describe()` 查询并补齐参数。CLI 和 Codex 按本阶段同一份命令定义生成 `usage`，只展示命令后缀。宿主原生操作由适配器给出调用建议。修改字段时，更新定义和相应业务处理即可。[命令渲染](../../cli/commands.py)

## 团队流程

架构在 `context` 的 `guidance.next` 中提供可选的下一步。`action` 标识动作，`instruction` 说明如何执行，`assignment` 可指定直接下级，`required` 表示主会话结束本轮前是否需要跟进。架构根据当前阶段、权限、委派进度和有效交接重新计算该字段。例如收到成员回复后，`next.action` 可为 `handoff`。宿主只转发提示。`solo` 直接返回角色说明和可用动作。[团队指引](../../architectures/_shared/coordination.py)

委派先产生待绑定任务与专用入口。实际会话经 `bind` 绑定后，成员按授权处理输入。`receive` 记录原始回复，`handoff` 选择采纳结论和版本。`shared-work` 还在成员交接与撤回时释放其认领。[委派记录](../../lib/delegation.py) · [会话](../../lib/sessions.py) · [工作板](../../architectures/shared_work/board.py)

两个团队架构都提供 `baseline`、`grant-input`、`review` 和 `receipts`。启用 `original-first` 时先登记原件初判，再追加成品授权。各架构在自己的事务里保存基线、授权和结论，共享会话独立性、版本有效性和复核覆盖规则。纯判断以最新证据 ID 为准。[复核规则](../../architectures/_shared/review.py)

`shared-work` 独有 `board`、`offer`、`note`、`message`、`claim`、`release`、`done`、`challenge` 和 `resolve`。事实表支持 `add-fact`、`update-fact`、`facts` 和 `questions`。同一事实的每次更正都会追加一条带作者和修订号的记录。[事实表](../../architectures/shared_work/factgraph.py)

## 内置架构的完成条件

三个内置架构都选择了公共的版本、证据和签收命令。它们各自实现 `assess`，在签收、终验和退出阶段时检查对应条件。`solo` 使用公共检查，两个团队架构额外检查成员交接和启用的复核要求。`guidance.next` 只影响会话提示，操作能否提交由相应命令判定。[命令示例](cli.md#文件版本与签收)

## 状态与提交

工作项保存跨阶段共享的文件版本、证据、交接和签收记录。每次启动阶段都由该架构创建新的私有状态。角色处理函数直接修改当前草稿，调用 `work.record(action, result)` 将私有快照和业务变更纳入同一次提交。只读查询用 `work.response` 返回结果。工作板、事实表和复核命令的业务结果位于 `result`。[草稿绑定](../../binding.py) · [事务执行](../../lib/execution.py)

`--require` 的要求随工作项进入后续阶段，`--stage-require` 仅在当前阶段生效。切换时先检查退出条件，再按目标架构和宿主能力创建新实例。`--carry` 指定可在下一阶段继续使用的成果。已经封存的团队仍能按原委派归档迟到回复。

正式切换成功后，响应带上新阶段的 `instructions`、`actions` 和 `guidance`。预检只展示拟议的变更。回执只保存切换结果，重试时仅当目标阶段仍在运行，才根据最新状态重新生成指引。

[切换与历史查询示例](cli.md#接班与切换阶段)

## 新增架构

1. 在 `architectures/` 下创建 Python 包和角色指南。先选一个现有架构作为布局参考，定义名称、版本、角色身份、项目设置和宿主要求。
2. 在本地定义命令表、角色权限、阶段初始状态与任务指引。文件、证据、会话和签收可直接引用 `lib` 中的函数与命令。使用公共签收、终验和阶段切换时，通过 `assess` 统一评估同一份选择。
3. 将包显式导入 `architectures/__init__.py`，添加唯一的名称映射。用新工作项验证帮助、角色可见性、只读查询、预演、提交和重放。
