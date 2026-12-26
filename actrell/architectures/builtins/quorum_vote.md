# quorum-vote 2.0

在固定选项中投票，每人可改票，达到人数门槛后可手动封票。

模块 `actrell.architectures.builtins.quorum_vote`

启动 `initial_state(choices: list[str], quorum: int = 1)`

按实际投票登记或改票。达到法定人数后可选择封票，按需从 tally 引用查看票数。

原子依赖 `collection` 1.0。完整架构依赖 无。

ballots 收集每人的最新选择。用 voting(state)、can_close(state)、tally(state) 查询，按需给 close 增加条件。

## 可供组合的内部处理函数

- 写入 `cast(voter: str, choice: str)` 登记一票。相同投票者再次投票会替换原选择，选项见当前上下文。

- 查询 `tally()` 统计所有选项的票数。

- 写入 `close(reason: str | None = None)` 达到法定人数后封票，可附上原因。

## 使用边界

传至少两个不同选项。先逐份登记真实投票，同一投票者的最新选择生效。达到门槛后同一工作可选 vote 或 close 表单。封票后推进确认完成，tally 引用保留票数。
