# task-submission-review 1.0

登记任务和提交，复核、退回或采纳结果。实际任务分派由调用者完成。

模块 `trellis.architectures.builtins.task_submission_review`

启动 `initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None, expected: list[str] | None = None, independent_review: bool = False)`

主 Agent 用 create_task 拆分任务，简单工作优先自行处理，适合分工时把 assignment 返回的单份说明交给成员。默认以 outcome 验收，仅为具体交付要求设置 criteria。交付版本时 expected 与 publish 名称须一致。只转发该成员的说明及获准材料，成员只返回结果，禁止访问实例及原始存储，主 Agent 操作实例，收件后用 submit 登记。独立复核启用 independent_review=true，交给未参与该成果及来源的另一位实际参与者。在原任务上用 review 登记复核，再 accept 采纳或 reject 退回。验收需要所有任务结案，采纳结果覆盖全部条件和预期成果。

原子依赖 `revisions` 1.0、`transitions` 1.0。完整架构依赖 无。

每项任务按 tasks.task_flow 流转。提交按任务修订，复核和决定绑定 submission_id。用 tasks.can_finish(state) 判断验收。

## 可导出的动作

- 写入 `create_task(title: str, question: str = '', responsibility: str = '', owner: str | None = None, expected: list[str] | None = None)` 登记任务及可选负责人。文字结果只需标题，需交付版本时才指定 expected。

- 查询 `tasks(task_id: str | None = None)` 查看任务、历次提交、复核和采纳决定。

- 查询 `assignment(task_id: str)` 取可单独转交的执行、修改或复核说明。主 Agent 负责登记成员回复。

- 写入 `publish(task_id: str, name: str, ref: str, sources: list[str] | None = None, description: str = '', author: str | None = None)` 为待提交任务登记成果。跨任务来源须选用已采纳的版本。

- 写入 `submit(task_id: str, result: str, versions: list[str] | None = None, submitter: str | None = None, basis: str = '', criteria: list[str] | None = None)` 主 Agent 登记结果和选定版本。submitter 默认采用负责人，改派时填写实际提交人。多项条件用 criteria 声明覆盖范围。

- 写入 `review(task_id: str, verdict: Literal['pass', 'fail', 'uncertain'], basis: str, reviewer: str | None = None)` 复核当前提交。开启独立复核时，复核人须独立于提交人、成果及上游作者。

- 写入 `accept(task_id: str, reason: str = '')` 采纳任务的当前提交及选定版本。已有复核时要求最新结论通过。

- 写入 `reject(task_id: str, reason: str)` 退回本次提交并记录原因，允许改版、重提。

- 写入 `withdraw(task_id: str, reason: str)` 撤销尚未采纳的任务。

- 写入 `finish(versions: list[str] | None = None)` 所有任务结案后验收，默认选择全部已采纳版本，至少需要一份已采纳结果。

- 查询 `artifacts(name: str | None = None)` 按登记顺序查看成果、版本和来源，可以按名称过滤。

## 使用边界

用 `create_task` 返回的 `task_id` 接续。摘要 `tasks` 中的 `next` 提示各任务下一步，`collaboration` 标出未覆盖条件和预期成果。任务要求的成果须在本次提交中选中。退回后重新提交会生成新标识，复核需重做。可为 `accept` 增加项目限制。署名由调用者提供，实际身份和文件交付由宿主核实。
