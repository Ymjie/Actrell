# 内置架构

各架构的启动参数、动作签名、依赖、限制与扩展入口见[随包能力索引](../../actrell/references/capabilities.md)。用 `run architectures 名称 --dev` 核对已安装版本。

以下示例从 Python 导入 Actrell。每段代码都可以在同一个项目里重新运行，新实例拥有自己的数据。

```python
from actrell import Runtime

runtime = Runtime(".")
```

## quorum-vote

以 `choices` 声明至少两个不同的选项，`quorum` 默认为 1。每位投票者保留最后一次选择。达到法定人数后开放 `close`，封票后仍可 `tally`。

```python
poll = runtime.activate("quorum-vote", {"choices": ["A", "B"], "quorum": 2})
poll.execute("cast", {"voter": "Alice", "choice": "A"})
poll.execute("cast", {"voter": "Bob", "choice": "B"})
poll.execute("close")
assert poll.execute("tally")["result"]["counts"] == {"A": 1, "B": 1}
```

## goal-acceptance

`goal-acceptance`、`task-submission-review`、`shared-workboard` 都接受 `outcome` 目标、`constraints` 限制、`criteria` 验收条件和 `expected` 预期成果名称。只传目标时，目标本身就是唯一的验收条件。`goal-acceptance` 用 `note` 和 `decide` 记录进展和决策，`block` 和 `resume` 暂停与恢复，`status` 查询历史，`cancel` 取消。完成或取消后只能查询。

```python
work = runtime.activate("goal-acceptance", {"outcome": "核对订单", "expected": ["report"]})
work.execute("publish", {"name": "raw", "ref": "orders.csv"})
work.execute("publish", {"name": "report", "ref": "report.xlsx", "sources": ["raw@1"]})
work.execute("evidence", {"basis": "各行金额与汇总相符", "versions": ["report@1"]})
work.execute("finish")
```

`publish` 按名称分配连续版本号，返回 `version_id`。`ref` 由调用者提供，可以是文件路径、链接或其他标识。`sources` 引用本实例的版本号。任何上游换版都会令相关旧成果和依据过期。用 `artifacts` 查版本历史。调用者负责实际交付和核验文件。

`goal-acceptance` 与 `shared-workboard` 用 `evidence` 按条件登记依据，同一条件以最新记录为准。`finish` 默认选取 `expected` 中名称对应的最新版本，也可以显式传入 `versions`。所有验收条件和选定版本都需要依据。单条件时可直接用 `finish` 的 `basis` 提交依据并完成验收。

## task-submission-review

主 Agent 按任务决定分工，简单工作可以自行完成。纯文字任务只需 `outcome`，直接 `submit` 结论和依据。`expected` 用于要求交付指定名称的成果版本。`context` 的 `tasks` 摘要用 `next` 标记待分配、执行、修改、复核或采纳的任务。用 `assignment(task_id)` 取单份说明转发给成员。待修改时包含退回原因，待审核时包含当前提交、成果引用及贡献者。主 Agent 收件后在原任务上登记提交和实际复核意见。

`collaboration.uncovered_criteria` 列出已采纳提交尚未覆盖的验收条件，`outstanding_outputs` 列出尚未采纳的预期成果。共享工作中的 `outstanding_outputs` 按最新依据的覆盖范围计算。

每次提交有独立的 `submission_id`。退回重提后，旧复核和决定仍可从 `tasks` 查到，新提交重新检查复核条件。任务使用 `task_id` 关联，状态从 `pending` 开始。`submit` 提交结果，`accept` 采纳，`reject` 退回后可以改版重提。`withdraw` 撤销未采纳的任务，`tasks` 查看历次提交、决定与复核。跨任务引用要求来源是已采纳的版本。

```python
work = runtime.activate("task-submission-review", {"outcome": "汇总重复订单", "independent_review": True})
task = work.execute("create_task", {"title": "核对编号", "owner": "Alice"})["result"]
key = task["task_id"]
work.execute("submit", {"task_id": key, "result": "41 重复", "basis": "见第 3、6 行"})
work.execute("review", {"task_id": key, "reviewer": "Bob", "verdict": "pass", "basis": "逐行复算一致"})
work.execute("accept", {"task_id": key})
work.execute("finish")
```

任务的 `expected` 约束本次提交必须选中的成果。用 `publish` 时传入所属的 `task_id`。多条件实例在 `submit` 中用 `criteria` 填写本次结果覆盖的条件。`finish` 要求所有任务已采纳或撤销，至少有一份已采纳提交，且采纳结果覆盖全部验收条件。默认选择所有已采纳版本，也可指定满足实例 `expected` 的子集。

## shared-workboard

主 Agent 可将项目位置、实例 ID 和职责交给成员，让成员直接接续同一实例。成员无法接入时，由主 Agent 代办。可自由讨论，影响他人判断的信息应登记到实例。`context` 中的 `collaboration` 列出可认领、已认领、待裁决的事项和未决问题 ID。收到认领成功的结果再开始工作，遇到竞争用 `board` 刷新。

`offer` 创建建议，`claim` 认领，`release` 交还或 `done` 登记结果。`note` 追加说明。`challenge` 创建异议，`resolve` 记录裁决。`board` 返回当前事项和事件，`since` 可传上次的游标。验收前要处理未完成的认领和未解决的异议，开放建议可以保留。

```python
work = runtime.activate("shared-workboard", {"outcome": "核实税率"})
key = work.execute("offer", {"text": "核对原件"})["result"]["item_id"]
work.execute("claim", {"item_id": key, "owner": "Alice"})
fact = work.execute("add_fact", {"title": "税率", "status": "open"})["result"]
work.execute("update_fact", {"fact_id": fact["fact_id"], "summary": "13%", "status": "resolved"})
work.execute("done", {"item_id": key, "result": "已核实"})
work.execute("finish", {"basis": "原件税率为 13%"})
```

`facts` 可按标识、标签或关键词查询，`history=True` 包含历史修订。`questions` 只列出最新状态为 `open` 的问题。

用 `review_brief(criterion)` 查询该条件的当前依据、版本引用、贡献者和最近复核。`outdated` 表示依据关联的成果或来源已更新，`unnamed` 表示独立复核缺少署名，`review` 表示尚需复核通过，`ready` 表示本条依据已满足复核条件。多个验收条件分别处理。

## 记名与复核

`task-submission-review` 和 `shared-workboard` 中的名字都是调用者提交的业务字段。`review` 记录 `pass`、`fail` 或 `uncertain` 及依据。委派架构按当前提交复核，共享架构按指定条件的最新依据复核。已有复核时，最近结论须为 `pass`。

启动时指定 `independent_review=True` 将复核设为必需。委派架构要求提交人记名，缺省采用任务负责人，复核人须与提交人、关联版本的作者和上游提交人不同。共享架构要求依据及关联版本的作者记名，复核人须独立于这些作者。换版或更新依据后需对新记录复核。

主 Agent 应将独立复核交给实际参与者中符合限制的另一人。按当前状态可采纳时开放 `accept`，可验收时开放 `finish`。多项任务并存时，以任务自身的 `next` 和提交记录为准。

## independent-analysis

启动时提供 `question`，建议约定统一的短答案格式。`participants` 将两位参与者的公开名字映射到职责，默认是 A、B 两位分析员。每个实例有自己的共享材料 `materials` 和按参与者提供的 `private` 材料。仅供分发的信息放在 `private` 内。工作成员只读取明确分配的材料，纯文字任务直接作答。完整实例、原始存储和目录浏览限主 Agent 使用，实际文件访问权限由宿主管理。

| 阶段 | 通信方式 | 分发范围 |
| --- | --- | --- |
| analysis | isolated | 题目、共享材料和本人的私有材料，提交前独立判断 |
| discussion | managed | 增加此前已公开的结论和依据，交流经架构分发 |
| deliberation | open | 题目、共享材料和已公开结果，允许自由交流 |

1. 主 Agent 调用 `round_plan`，每轮为每名成员建立独立的新会话，仅转发其 `assignment`。中断后重新查询计划即可获得剩余任务。无法启动独立会话时保留进度并报告缺口。
2. 使用 `submit(round, participant, conclusion, basis, session=None)` 登记真实回答。会话标识可得时填写，每个标识只用一次。收齐后状态为 `ready`，调用 `publish(round)` 一次公开双方结果。
3. 去掉首尾空白后结论相同即结束，有分歧则转入下一阶段。开放交流后仍有分歧时以 `complete` 结束，`consensus` 为空。`published` 可查看各轮有效结果。
4. 发现受控轮次有通信违规时调用 `report_violation(round, reason)`。即使已结束，受影响轮次及后续结果也会失效，按新轮号从受影响阶段重新组织执行。通信和文件访问范围由参与者遵守，Actrell 校验提交与公开条件。
