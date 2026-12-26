# 可选 Python 约束

在 ARCHITECTURE.md 同目录增加 `constraints.py`，或建 `constraints/__init__.py` 显式导出回调并使用包内相对导入。两种入口互斥。快照包含包内所有 .py，外部依赖需由运行环境提供。代码在宿主进程中运行，只安装可信作者的约束。运行定义只接收 JSON。

以下示例采用已有业务数据名 research、evidence、source、content。给已有架构添加约束时，先核对实例的 definition 与业务字段。

```python
from actrell import ConstraintViolation


def validate_submission(ctx):
    if ctx.work.kind == "research":
        evidence = ctx.submission["evidence"]
        if len({item["source"].strip() for item in evidence}) < 2:
            raise ConstraintViolation("evidence", "请提供两个不同的来源")
        for index, item in enumerate(evidence):
            if not item["content"].strip():
                raise ConstraintViolation(f"evidence[{index}].content", "请补充证据内容")
```

只实现需要的同步单参数函数。validate 系列成功时隐式返回 None；拒绝时抛出 `ConstraintViolation(field=字段路径, message=修正说明)`。回调异常会中止此次事务。预演同样检查。回调保持确定性，避免外部写入和依赖模块全局状态。

| 回调 | 时机与额外上下文 |
| --- | --- |
| validate_definition | 登记前，ctx.definition 是规范化定义 |
| validate_activation | 绑定 inputs 与实例角色后 |
| validate_role | 初始、增设、修订时检查 ctx.role |
| validate_proposal | 检查待加入的 ctx.work，含合并契约 |
| validate_claim | 核对 ctx.work 和 ctx.participant |
| validate_submission | 核对 ctx.submission、ctx.work、ctx.participant，独立复核类型为 review |
| validate_advance | 队列推进后、确认前，拒绝会撤销本轮推进 |
| check_completion | 返回缺口字符串列表，空列表表示 Python 条件全部满足。普通未完成允许继续工作 |
| validate_change | 核对 ctx.change 中的正式变更、操作者和依据，审批通过时重验 |
| validate_work_type | 核对 ctx.work_type 的新版本 |
| validate_obligation | 核对 ctx.obligation 与关联成果 |
| validate_delivery | 核对 ctx.delivery 候选及依据 |
| validate_state | 业务事务提交前核对 ctx.state 到 ctx.proposed_state 的变化 |

ctx.definition、inputs、roles、works、results、state 和 proposed_state 是只读映射，数组呈现为 tuple。可用 ctx.work.kind，键与映射方法同名时用下标，如 `ctx.results[ref]["values"]`。无关阶段的 work、submission、participant、role 为 None。works 和 results 按 W、R 编号索引，包含待提交的记录。state.current 按工作类型及唯一键（默认 W 编号）映射到当前采纳的 R 编号；state.final 指向最终成果。validate_state 中 state 为变更前，proposed_state 为变更后。其他回调读取当前草稿。Memory 独立于回调。多对象校验参考[投票约束](../architectures/quorum-vote/constraints.py)。

ctx.business 和 ctx.proposed_business 按分区名返回值，validate_change 和 validate_state 可比较变更前与拟提交状态。ctx.work_types、ctx.decisions、ctx.obligations、ctx.resources 提供实例记录。ctx.delivery 可为空，多成果时用它的 results 查询。validate_state 的 ctx.change 标识当前正式操作。业务状态通过正式提议写入，回调只读。
