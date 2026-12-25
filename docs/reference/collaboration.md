# 按轮协作

`trellis.collaboration` 提供可选 Python 组件。架构在实例的 JSON 状态里定义参与者、材料和轮次。宿主在动作事务之外运行工作会话并提交回执。以下示例用 [independent-consensus](builtins.md#independent-consensus) 跑通两轮模拟分析。

## Python 参考调用器

宿主从外部调用 `run_round(instance, host)`。它先向实例查询 `round_plan`，再按任务回调 `host.run`，把回执交给 `submit`，最后用 `publish` 公开结果。架构只通过动作接收数据，宿主对象由调用器持有。已有调度器可以用 Python 或 CLI 直接调用这些动作，自行安排并行执行。

```python
from tempfile import TemporaryDirectory

from trellis import Runtime
from trellis.collaboration import Receipt, run_round


class SimulatedHost:
    capabilities = ["independent_context", "isolated", "managed"]

    def run(self, *, key, requirements, assignment):
        _, number, member = key
        value = "13" if number == 1 and member == "A" else "12"
        result = {"conclusion": value, "basis": "模拟复算"}
        return Receipt(f"mock-{number}-{member}", requirements["required"], result)


with TemporaryDirectory() as project:
    work = Runtime(project).activate("independent-consensus", {"question": "金额是多少？"})
    host = SimulatedHost()
    assert run_round(work, host)["phase"] == "discussion"
    assert run_round(work, host)["consensus"] == "12"
    assert len(work.execute("published")["result"]) == 2
```

模拟宿主用固定回执验证业务流程。实际宿主实现 `Host` 的两个成员。

- `capabilities` 列出宿主具备的能力。`run_round` 用它查询 `round_plan`。若 `missing` 非空，直接返回等待状态、轮号和缺口。
- `run(*, key, requirements, assignment)` 接到执行请求。`key` 是稳定的 `(instance_id, round, participant)`，供宿主去重和恢复。按 `requirements` 建立执行环境，只将该成员的 `assignment` 交给工作会话。以 `Receipt(session, capabilities, result)` 返回实际会话标识、这次兑现的能力和业务结果。前两项取自宿主，工作会话只提供 `result`。

参考调用器按顺序派发，一次处理当前轮。每份回执立即提交，收齐后调用 `publish`，返回架构给出的最新摘要。普通执行异常向上传递，重开实例后重新调用只分发待完成任务。外部会话已完成而回执尚未提交时，宿主可以按 `key` 找回原结果。并发修改导致 `RevisionConflict` 时重新查询状态。已完成的实例通过 `published` 读取结果。

发现受控轮次通信违规时，宿主在 `run` 中抛出 `CommunicationViolation(reason)`，调用器立即执行 `report_violation` 并返回含 `violation` 的新摘要。事后发现的违规通过同名动作指定原轮号报告。重新分发时遵循最新计划，已发出的材料需要由宿主在新会话中隔离。

## 宿主与工作会话的边界

可信宿主持有项目和实例。完整的 `Instance.state`、`round_plan`、命令行、原始存储及请求回执都可包含私有信息。工作会话只接收宿主分发的单份输入，返回可公开的结论及依据。架构检查已提交的回执和信息公开时机，宿主负责执行实际限制并核实会话身份。

`isolated` 要求隔离上下文并限制输入输出，`managed` 允许按架构指定的接收者和时机传递信息。两者都需要约束会话继承、直接消息、文件、工具和中转渠道。`open` 允许自由沟通，架构仍决定公开哪些结果。工作区里的路径或链接由宿主按授权解析。宿主无法兑现要求时应如实报告能力缺口。

## 编写自己的架构

组件按需组合，临时对象在动作内从 JSON 构建。架构自行定义业务字段、分歧判断、结果校验、公开与重开条件。`run_round` 使用 `round_plan`、`submit`、`publish` 和 `report_violation` 这四个动作，签名见[内置实现](../../architectures/independent_consensus/__init__.py)。

| 组件 | 用法 |
| --- | --- |
| `Participants(roles)` | 定义参与者到职责的映射，`pending(receipts)` 按成员顺序列出缺少回执的参与者 |
| `Workspace(shared, private)` | `inputs(member, published, include_private=True)` 组合共享材料、该成员的私有材料和架构为其选出的已发布信息 |
| `Communication(mode, required=(), preferred=())` | `managed` 和 `isolated` 默认要求 `independent_context` 和对应模式的能力。`required` 增加必需能力，`preferred` 表达建议 |
| `Execution(number, participants, communication, receipts)` | 绑定当前轮号和状态中的回执字典。`plan(capabilities, assignment)` 按成员回调生成待执行任务。`submit` 校验轮号、成员、会话和实际能力后写入回执，`prior_sessions` 可用于排除旧会话 |

生成任务的回调接收成员名，返回给该成员的任务内容。将可见范围控制放在回调里，例如只把已发布的质询交给被质询者。回调与动作都在 Trellis 事务语义下求值，外部派发放在宿主侧，避免预演或失败回滚时产生外部副作用。
