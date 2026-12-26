# shared-workboard 2.0

认领共享事项、更新事实、裁决异议并按条件验收。

模块 `actrell.architectures.builtins.shared_workboard`

启动 `initial_state(outcome: str, criteria: list[str] | None = None, constraints: list[str] | None = None, expected: list[str] | None = None, independent_review: bool = False)`

成员可直接接续共享工作板。提议事项后由任意成员领取，提交结果或交还。管理工作用于维护事实、异议、成果与验收依据。独立复核必须由贡献者以外的实际人员完成。

原子依赖 `revisions` 1.0、`transitions` 1.0。完整架构依赖 无。

每个事项独立按 board.FLOW 流转。事实、成果、依据、复核各有修订分区。用 can_finish(state) 查询验收条件。

## 可供组合的内部处理函数

- 查询 `board(since: int = 0)` 查看事项和指定游标之后的事件，cursor 可用于下次查询。

- 写入 `offer(text: str, author: str | None = None)` 提出可认领事项，未认领的建议可以留待后续。

- 写入 `claim(item_id: str, owner: str | None = None)` 认领开放事项，成功后开始执行。若已被认领，刷新 board 选择其他工作。

- 写入 `release(item_id: str, reason: str = '')` 释放已认领事项，保留认领历史。

- 写入 `done(item_id: str, result: str)` 登记已认领事项的结果。

- 写入 `note(text: str, author: str | None = None)` 追加一条共享说明。

- 写入 `challenge(text: str, author: str | None = None)` 提出需要裁决的异议。

- 写入 `resolve(item_id: str, resolution: str, author: str | None = None)` 解决异议并记录裁决。

- 写入 `add_fact(title: str, summary: str = '', status: Literal['observed', 'open', 'resolved'] = 'observed', tags: list[str] | None = None, author: str | None = None)` 登记事实，status 为 open 时列入待核对问题。

- 写入 `update_fact(fact_id: str, title: str | None = None, summary: str | None = None, status: Literal['observed', 'open', 'resolved'] | None = None, tags: list[str] | None = None, author: str | None = None)` 在现有事实上追加修订，保留先前版本及各次署名。

- 查询 `facts(fact_id: str | None = None, tag: str | None = None, query: str | None = None, history: bool = False)` 按标识、标签或关键词搜索，可选择包含历史记录。

- 查询 `questions()` 查看最新状态为 open 的问题。

- 写入 `publish(name: str, ref: str, sources: list[str] | None = None, description: str = '', author: str | None = None)` 登记成果引用。同名自动递增版本，sources 填本实例内的来源版本 ID。

- 查询 `artifacts(name: str | None = None)` 按登记顺序查看成果、版本和来源，可以按名称过滤。

- 写入 `evidence(basis: str, criterion: str | None = None, versions: list[str] | None = None, author: str | None = None)` 为一项验收条件追加依据。单条件可省略 criterion，同一条件采用最新记录。

- 查询 `review_brief(criterion: str | None = None)` 查看指定条件的最新依据、关联版本及来源作者和最近复核。多项条件时指定 criterion。

- 写入 `review(verdict: Literal['pass', 'fail', 'uncertain'], basis: str, reviewer: str | None = None, criterion: str | None = None)` 复核一项条件的最新依据及关联版本。独立复核需要为依据、版本和复核人记名。

- 写入 `finish(versions: list[str] | None = None, basis: str | None = None)` 核对未完成的认领、未决异议、选定版本及最新依据的复核结果。

## 使用边界

提出目标后领取事项，提交 result 及实际署名。工作板管理表单用于记录说明、事实、异议、成果和条件依据。用 board、facts、artifacts 和依据编号引用详情。独立复核须由贡献者以外的参与者完成。依据换版或成果来源失效后重新核对。活动提议和异议结清后验收。
