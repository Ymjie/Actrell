# 架构

一个工作项在激活时选定架构。需要换一种协作方式时，新建工作项，通过任务说明或文件传递成果。旧工作项仍可按原 ID 查询。

## 从哪里读代码

| 架构 | 协作规则 | 实现 |
| --- | --- | --- |
| `solo` | 主会话独立发布、自检和签收 | [接口](../../architectures/solo/api.py) · [验收](../../architectures/solo/lib/acceptance.py) |
| `delegated-work` | 主会话组织和验收，交付物须来自已采纳的实施成员 | [委派与交接](../../architectures/delegated_work/collaboration.py) · [交付归属](../../architectures/delegated_work/review.py) |
| `shared-work` | 主会话可参与实施，至少采纳一名实施成员的交接，未决异议和未完成认领会阻止验收 | [工作板](../../architectures/shared_work/board.py) · [验收](../../architectures/shared_work/review.py) |
| `vote` | 主会话按投票者标识登记选择，达到法定人数后关闭 | [初始化](../../architectures/vote/__init__.py) · [接口与计票](../../architectures/vote/api.py) |

## 接口声明

从 `vote` 开始读。架构包在 `__init__.py` 中声明名称、说明、宿主要求、角色、初始化字段 `inputs`、`initial_state(store, settings, args)` 和 `context(work, *, brief=False)`。`commands = collect(api)` 只收集该模块自己用 `@action` 标记的函数。可以传入多个模块，如 `collect(api, collaboration, review)`。实现细节和辅助函数放在架构自己的 `lib/`，待多个架构出现稳定共性再评估 Toolkit。[注册表](../../architectures/__init__.py)

`initial_state` 接收工作项存储位置、当前架构的项目设置和已校验的激活参数，返回架构自己的 `state`。需要文件空间的架构可以用 `store.project` 和 `store.work_id` 确定路径，交给 `prepare_workspace(work)` 在创建时分配。读取时用 `validate(state)` 检查私有数据。[单会话初始化](../../architectures/solo/lib/work.py)

下面以固定选项为例。写接口同时定义参数、用法和业务规则。

```python
from trellis.kernel import action

@action(group="投票")
def cast(work, voter: str, choice: str):
    """登记或替换一个投票者的选择。

    Example: cast --voter A --choice yes
    """
    if choice not in work.state["choices"]:
        raise ValueError("unknown vote choice")
    votes = work.state["votes"]
    if votes.get(voter) != choice:
        votes[voter] = choice
        work.changed("vote", voter=voter, choice=choice)
    return work.response(voter=voter, choice=choice, total=len(votes))
```

函数名的下划线转为连字符。签名决定必填字段、默认值和类型，`fields` 可补充位置参数、说明或互斥关系。文档字符串的正文和 `Example:` 后的示例进入帮助。示例依赖实际数据时，可以用 `describe_action` 补充当前可选值和用法，`vote` 用工作项的首个实际选项生成示例。复杂批次或需要请求 ID 的操作可以用 `params` 显式声明字段，函数接收 `(work, call)`。[接口生成](../../kernel/interfaces.py) · [字段校验](../../kernel/contracts.py)

写操作修改 `work.state`，用 `work.changed(...)` 标记变更，返回 `work.response(...)`。同一请求中多次变更合并为一个修订。调用 `work.discard()` 可以返回验收缺口并丢弃草稿和本次回执。`mode="read"` 用于查询。文件签收等外部操作可声明 `before_commit`、`after_commit` 和 `on_replay`。[事务执行](../../kernel/execution.py)

## 角色和成员

`roles` 指定允许调用的身份，默认是主会话。`public=True` 向所有已验证身份开放，`internal=True` 仅供宿主观察。`guard` 校验实时授权，`targets` 提供可操作对象。团队架构通过 `participants` 提供成员身份，`entry` 处理待绑定和已关闭的成员入口，`attach` 在草稿上挂载本架构所需的对象。[成员接入](../../architectures/shared_work/lib/coordination.py)

主会话的 `context` 提供职责、当前事实和 `groups`。内核依据调用身份、宿主能力、工作项状态和架构规则筛选可用接口。投票关闭后，`help 投票` 只列出 `context` 和 `tally`。例如 `help 协作` 列出可用接口，`help handoff` 进一步提供实际目标和所需字段。Python 使用 `handle.describe("handoff")` 读取同一份契约。模型根据任务决定协作顺序，架构在提交时检查业务条件。[CLI 示例](cli.md) · [运行时接口](runtime.md)
