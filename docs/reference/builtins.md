# 内置架构

通过 [Skill 运行协议](../../actrell/SKILL.md)使用所有架构。运行 `actrell/run architectures 名称` 核对启动要求。开发者可加 `--dev` 检查内部函数和依赖。

| 架构 | 工作及交付条件 |
|---|---|
| [research-brief](../../actrell/architectures/builtins/research_brief.md) | 主控提出调研方向、填写动态字段并引用证据，逐题覆盖后附收尾判断提交简报 |
| [quorum-vote](../../actrell/architectures/builtins/quorum_vote.md) | 登记实际选择，达到人数门槛后手动封票 |
| [goal-acceptance](../../actrell/architectures/builtins/goal_acceptance.md) | 记录进度、版本与条件依据，按覆盖范围验收 |
| [task-submission-review](../../actrell/architectures/builtins/task_submission_review/README.md) | 提议任务，提交、复核并采纳具体版本，支持退回重提 |
| [shared-workboard](../../actrell/architectures/builtins/shared_workboard/README.md) | 协作领取、更新共享事实、解决异议并按依据验收 |
| [independent-analysis](../../actrell/architectures/builtins/independent_analysis.md) | 独立会话按轮收齐后统一公开，封存前可纠正违规 |

## 投票示例

```python
from actrell import Runtime

poll = Runtime(".").activate("quorum-vote", {"choices": ["A", "B"]})
poll.advance()
first = poll.claim()["works"][0]
poll.submit(first["claim"], {"voter": "Alice", "choice": "A"})
poll.advance()
second = poll.claim()["works"][0]
poll.submit(second["claim"], form="close")
assert poll.advance()["result"]["counts"] == {"A": 1, "B": 0}
```
