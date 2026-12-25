# independent-analysis 1.0

两人先独立分析，再分轮公开与讨论，结束时可保留分歧。

模块 `actrell.architectures.builtins.independent_analysis`

启动 `initial_state(question: str, materials: list[str] | None = None, participants: dict[str, str] | None = None, private: dict[str, list[str]] | None = None)`

仅主 Agent 持有实例。question 包括共同问题和结论格式。成员名会公开，私有材料仅填入对应成员的 private。每轮为两位分析员各建一个真实的新会话，从空白上下文开始，禁止继承主会话或用多个署名代替。只转发各自的 round_plan 任务，保留文件访问限制。无法组织独立会话时保留进度并报告缺口。用 submit 登记实际回答，收齐后 publish，二者均须填写当前 round。结论一致或开放交流结束后用 published 交付。发现受控轮次违规时用 report_violation 重开。

原子依赖 `collection` 1.0、`transitions` 1.0。完整架构依赖 无。

每轮 inbox 独立收件。用 pending(state)、ready(state)、published(state) 查询进度和公开结果。

## 可导出的动作

- 查询 `published()` 查询已统一公开且仍然有效的各轮结论和依据。

- 查询 `round_plan()` 获取本轮待完成任务。主 Agent 只向每个成员转发该成员的一份 assignment。

- 写入 `submit(round: int, participant: str, conclusion: str, basis: str, session: str | None = None)` 登记一名成员的可公开结论和依据。取得真实会话标识时填入 session，否则省略。

- 写入 `publish(round: int)` 用当前轮号 round 统一公开两份结果。结论一致即结束，有分歧依次转入受控讨论、开放交流。

- 写入 `report_violation(round: int, reason: str)` 报告受控轮次的通信违规。作废本轮及其后续结果，从受影响阶段用新轮号重新执行。

## 使用边界

`participants` 是两个公开名字到职责的映射，默认 A、B。`private` 按名字给出材料列表。摘要含轮号、状态与通信范围。每人每轮提交一次，结论去除首尾空白后相同即结束，否则依次进入受控讨论和开放交流，最后仍可保留分歧。受控轮次违规会作废该轮及后续结果。可限制 `publish` 或裁剪查询。会话独立性和材料访问依赖宿主控制。
