# Trellis

Trellis 是面向 LLM 的可编程架构运行时。开发者用 Python 定义架构的状态和操作。调用者选择架构、启动实例，凭实例 ID 读取状态和提交动作。一个架构可以同时运行多个独立实例。

需要 Python 3.12 和支持文件锁、原子替换的 POSIX 文件系统。将 `trellis/` 放在项目根目录，从项目根目录运行下面的示例。运行时只依赖 Python 标准库。

## 一次投票

```python
from trellis import Runtime

runtime = Runtime(".")
print(runtime.architectures())
print(runtime.describe("vote")["inputs"])

poll = runtime.activate("vote", {"choices": ["上午", "下午"], "quorum": 2})
print(poll.id, poll.context())
print(poll.describe("cast"))
poll.execute("cast", {"voter": "Alice", "choice": "上午"})

# 另一个调用者使用相同项目目录和实例 ID 接续。
continued = Runtime(".").open(poll.id)
continued.execute("cast", {"voter": "Bob", "choice": "上午"})
continued.execute("close")
assert poll.execute("tally")["result"]["counts"] == {"上午": 2, "下午": 0}
```

再次启动 Python 后，用 `runtime.instances()` 找到实例 ID。用 `instance.context()` 取得当前摘要和接口分组，`instance.describe()` 获取可调用动作，`instance.describe(name)` 查看参数和示例。

## 选择架构

| 名称 | 用途 |
| --- | --- |
| [vote](reference/builtins.md#vote) | 收集固定选项的投票，达到法定人数后封票 |
| [solo](reference/builtins.md#solo) | 记录目标、进展、版本和验收依据 |
| [delegated-work](reference/builtins.md#delegated-work) | 分解任务，逐次提交、退回和采纳成果 |
| [shared-work](reference/builtins.md#shared-work) | 认领事项、整理共享事实、裁决异议 |

用 [单文件示例](reference/architecture.md) 编写自己的架构。接口、并发和故障恢复见 [Python API](reference/runtime.md)。版本变化见 [变更记录](CHANGELOG.md)。

在 `trellis/` 目录执行 `python3.12 -B -m unittest` 运行测试。
