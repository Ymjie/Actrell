# task-submission-review 2.0

登记任务和提交，复核、退回或采纳结果。实际任务分派由调用者完成。

模块 `actrell.architectures.builtins.task_submission_review`

启动 `initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None, expected: list[str] | None = None, independent_review: bool = False)`

主控按目标提议工作，仅转交单份说明与获准材料。需要交付文件时先登记版本，再随结果提交版本 ID。复核绑定确切提交，独立复核必须由成果及上游贡献者以外的实际人员完成。逐项采纳或退回，覆盖条件和预期成果后确认验收。

原子依赖 `revisions` 1.0、`transitions` 1.0。完整架构依赖 无。

每项任务按 tasks.task_flow 流转。提交按任务修订，复核和决定绑定 submission_id。用 tasks.can_finish(state) 判断验收。

## 可供组合的内部处理函数

- 写入 `create_task(title: str, question: str = '', responsibility: str = '', owner: str | None = None, expected: list[str] | None = None)` 登记任务及可选负责人。每次提交都须带齐任务 expected。可能先收到无成果版本的来件时省略任务 expected。

- 查询 `tasks(task_id: str | None = None)` 查看任务、历次提交、复核和采纳决定。

- 查询 `assignment(task_id: str)` 取可单独转交的执行、修改或复核说明。主 Agent 负责登记成员回复。

- 写入 `publish(task_id: str, name: str, ref: str, sources: list[str] | None = None, description: str = '', author: str | None = None)` 为待提交任务登记成果。跨任务来源须选用已采纳的版本。

- 写入 `submit(task_id: str, result: str, versions: list[str] | None = None, submitter: str | None = None, basis: str = '', criteria: list[str] | None = None)` 主 Agent 登记结果和选定版本。submitter 默认采用负责人，改派时填写实际提交人。多项条件用 criteria 声明覆盖范围。

- 写入 `review(task_id: str, verdict: Literal['pass', 'fail', 'uncertain'], basis: str, reviewer: str | None = None)` 复核当前提交。转录前核对回执对应的 submission_id。开启独立复核时，复核人须独立于提交人、成果及上游作者。

- 写入 `accept(task_id: str, reason: str = '')` 采纳任务的当前提交及选定版本。已有复核时要求最新结论通过。

- 写入 `reject(task_id: str, reason: str)` 退回本次提交并记录原因，允许改版、重提。

- 写入 `withdraw(task_id: str, reason: str)` 撤销尚未采纳的任务。

- 写入 `finish(versions: list[str] | None = None)` 所有任务结案后验收，默认选择全部已采纳版本，至少需要一份已采纳结果。

- 查询 `artifacts(name: str | None = None)` 按登记顺序查看成果、版本和来源，可以按名称过滤。

## 使用边界

主控用 objective 创建工作，inputs.owner 记名，inputs.expected 声明每次提交必须包含的成果名称。若首轮可能受阻，先仅要求实例级交付。publish 表单登记成果，按新领取凭据提交 deliver 表单并携带版本 ID。上游须已被采纳。复核和采纳、退回各自绑定同一 submission_id。独立复核时核对提交者、成果及上游作者。按任务编号查看历史，artifacts 查看成果。
