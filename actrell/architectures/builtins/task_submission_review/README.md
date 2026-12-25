# task-submission-review 1.0

登记任务和提交，复核、退回或采纳结果。实际任务分派由调用者完成。

模块 `actrell.architectures.builtins.task_submission_review`

启动 `initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None, expected: list[str] | None = None, independent_review: bool = False)`

主 Agent 用 create_task 拆分任务，简单工作优先自行处理，适合分工时把 assignment 返回的单份说明交给成员。默认以 outcome 验收。criteria 只写成果内容条件，例如名额上限或公告截止时间，并在提交前明确由哪项任务覆盖。独立复核、已采纳来源和任务结案由动作检查。来件保留等额外流程要求放在 constraints。启动参数 expected 列出最终交付名称。任务 expected 要求每次提交带齐列出的成果；可能先收无成果版本的受阻来件时省略任务 expected。改版时 publish 沿用同一成果名称。只转发该成员的说明及获准材料，成员只返回结果，禁止访问实例及原始存储，主 Agent 操作实例，收件后用 submit 登记。独立复核启用 independent_review=true，交给未参与该成果及来源的另一位实际参与者。在原任务上用 review 登记针对本次 submission_id 的实际回执，再 accept 采纳或 reject 退回。验收需要所有任务结案，采纳结果覆盖全部条件和预期成果。

原子依赖 `revisions` 1.0、`transitions` 1.0。完整架构依赖 无。

每项任务按 tasks.task_flow 流转。提交按任务修订，复核和决定绑定 submission_id。用 tasks.can_finish(state) 判断验收。

## 可导出的动作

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

用 `create_task` 返回的 `task_id` 接续。`context` 的 `tasks.next` 提示各任务下一步，`collaboration` 标出未覆盖条件和预期成果。任务要求的成果须在本次提交中选中。改版时保持成果 `name`，用 `ref` 指向新文件，通过 `sources` 记录实际使用的上游版本 ID。可为 `accept` 增加项目限制。

例如两项工作分别交付经核对的名额表和公告，`criteria` 可写“名额不超过场地限额”和“公告含报名时间与地点”，分别由两项任务的修订稿覆盖。`submit.criteria` 使用实例中的完整字符串。独立复核由 `independent_review` 控制，已采纳来源由 `publish` 检查，任务结案由 `finish` 检查。

若公告首版引用尚未采纳的名额表，在启动参数的 `expected` 中保留 `notice`，创建公告任务时省略任务级 `expected`。先保留原件，在公告任务中用无 `versions` 的 `submit` 登记受阻原因，再登记复核并退回。同一任务收到合规改版后，发布 `notice`，提交时带上新版本并复核。最终 `finish` 会检查是否采纳了 `notice`。

`submit` 和复核阶段的 `assignment` 都返回 `submission_id`。交接复核时一并传递该标识。转录回执前，用 `assignment` 核对当前提交，使用同次查询返回的 `revision` 作为 `review` 的 `--expected-revision`，防止核对后又发生退回和重提。重提后需要新提交自己的复核。调用者负责核对署名和回执所指的确切来件。对上游成果的复核只能用于那份成果对应的提交。
