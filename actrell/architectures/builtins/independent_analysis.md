# independent-analysis 2.0

两人先独立分析，再分轮公开与讨论，结束时可保留分歧。

模块 `actrell.architectures.builtins.independent_analysis`

启动 `initial_state(question: str, materials: list[str] | None = None, participants: dict[str, str] | None = None, private: dict[str, list[str]] | None = None)`

主 Agent 独占实例。每轮为每人新建独立空白会话，仅转发该人的工作说明与获准材料。禁止继承主会话、共用会话或用署名模拟独立参与者。无法满足时报告受阻。逐份登记真实回答。收齐后推进以统一公开。发现受控轮次违规须在最终推进前提出纠错。

原子依赖 `collection` 1.0、`transitions` 1.0。完整架构依赖 无。

每轮 inbox 独立收件。用 pending(state)、ready(state)、published(state) 查询进度和公开结果。

## 可供组合的内部处理函数

- 查询 `published()` 查询已统一公开且仍然有效的各轮结论和依据。

- 查询 `round_plan()` 获取本轮待完成任务。主 Agent 只向每个成员转发该成员的一份 assignment。

- 写入 `submit(round: int, participant: str, conclusion: str, basis: str, session: str | None = None)` 登记一名成员的可公开结论和依据。取得真实会话标识时填入 session，否则省略。

- 写入 `publish(round: int)` 用当前轮号 round 统一公开两份结果。结论一致即结束，有分歧依次转入受控讨论、开放交流。

- 写入 `report_violation(round: int, reason: str)` 报告受控轮次的通信违规。作废本轮及其后续结果，从受影响阶段用新轮号重新执行。

## 使用边界

主控只转发各自的 details。每轮两名分析员各用一段真实的新会话，实际会话隔离由宿主落实。领取时已绑定轮次与成员。双方收齐后推进统一公开，意见相同即完成。分歧依次进入受控讨论和开放交流，最终可保留分歧。用 published 引用查询。封存前可提议 correction，inputs.round 指定违规轮次，提交原因后该轮及后续结果作废。
