# quorum-vote 1.0

在固定选项中投票，每人可改票，达到人数门槛后可手动封票。

模块 `actrell.architectures.builtins.quorum_vote`

启动 `initial_state(choices: list[str], quorum: int = 1)`

用 cast 登记或修改选择，tally 查看票数，达到法定人数后可用 close 封票。

原子依赖 `collection` 1.0。完整架构依赖 无。

ballots 收集每人的最新选择。用 voting(state)、can_close(state)、tally(state) 查询，按需给 close 增加条件。

## 可导出的动作

- 写入 `cast(voter: str, choice: str)` 登记一票。相同投票者再次投票会替换原选择，选项见当前上下文。

- 查询 `tally()` 统计所有选项的票数。

- 写入 `close(reason: str | None = None)` 达到法定人数后封票，可附上原因。

## 使用边界

`choices` 至少两个不同的非空白字符串，`quorum` 为正整数。摘要含选项、门槛、人数和封票标记。`tally` 在封票前也能查看，返回 `counts`、`total` 和 `closed`。若需延迟公开，可给该查询加条件。投票人标识由调用者提供，身份核实和并列处理由项目决定。
