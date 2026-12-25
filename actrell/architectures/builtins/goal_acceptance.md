# goal-acceptance 1.0

记录目标、进展、决策、成果和依据，按条件验收。

模块 `actrell.architectures.builtins.goal_acceptance`

启动 `initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None, expected: list[str] | None = None)`

用 note 和 decide 记录进展。按条件登记 evidence，最后用 finish 选择成果版本。

原子依赖 `revisions` 1.0、`transitions` 1.0。完整架构依赖 无。

工作状态由 FLOW 约束。history 保存进展，artifacts 和 evidence 分别按成果名和验收条件修订。

## 可导出的动作

- 查询 `context()` 查看目标、验收条件、当前版本和最近一条进展。

- 查询 `status()` 查看进展历史、依据和最终验收记录。

- 写入 `note(text: str)` 追加进度说明。

- 写入 `decide(reason: str)` 记录决策和原因。

- 写入 `block(reason: str)` 登记阻塞原因并暂停工作。

- 写入 `resume()` 恢复已暂停的工作。

- 写入 `finish(versions: list[str] | None = None, basis: str | None = None)` 验收选定版本并结束。单条件可直接提交 basis，默认选择预期成果的最新版本。

- 写入 `cancel(reason: str)` 记录原因并取消工作。

- 写入 `publish(name: str, ref: str, sources: list[str] | None = None, description: str = '', author: str | None = None)` 登记成果引用。同名自动递增版本，sources 填本实例内的来源版本 ID。

- 查询 `artifacts(name: str | None = None)` 按登记顺序查看成果、版本和来源，可以按名称过滤。

- 写入 `evidence(basis: str, criterion: str | None = None, versions: list[str] | None = None, author: str | None = None)` 为一项验收条件追加依据。单条件可省略 criterion，同一条件采用最新记录。

## 使用边界

默认以目标为唯一条件。摘要含 `status`、`latest`、`recent` 和 `transitions`。阻塞时先恢复，完成或取消后仅可查询。`publish` 返回 `version_id`，来源换版后更新成果和相应依据。`finish` 要求各条件最新依据覆盖所选有效版本，默认选择 `expected` 的最新版。可对 `finish` 叠加项目条件。文件实际内容和依据真实性由调用者核验。
