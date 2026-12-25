# Trellis

Trellis 是面向 LLM 的可编程架构运行时。开发者用 Python 定义架构的状态和操作。调用者选择架构、启动实例，凭实例 ID 读取状态和提交动作。一个架构可以同时运行多个独立实例。

需要 Python 3.12 和支持文件锁、原子替换的 POSIX 文件系统。运行时只依赖 Python 标准库。下面的示例假定工作项目根目录下有完整的 `trellis/` 包。

## 通过 Agent 使用

整个 `trellis/` 目录就是一份 [Skill](../SKILL.md)。以 Codex 为例，在工作项目根目录创建项目级发现入口。

```sh
mkdir -p .agents/skills
entry=.agents/skills/trellis
if [ "$(readlink "$entry")" = ../../trellis/hosts/codex ]; then
    unlink "$entry"
fi
if [ ! -e "$entry" ] && [ ! -L "$entry" ]; then
    ln -s ../../trellis "$entry"
fi
test "$entry/SKILL.md" -ef trellis/SKILL.md
```

上面的命令也会更新指向 `../../trellis/hosts/codex` 的旧链接。最后一行检查项目入口与包内的 Skill 是否指向同一个文件。其他支持 Skill 的 Agent 可以将同一个目录放在各自的发现路径下。

从工作项目根目录开启新的 Codex 会话，用 `$trellis` 调用，或用下面这样的自然语言请求。

> 用 Trellis 开一次投票，选项是上午和下午，两票即可封票。先记录 Alice 选择上午，告诉我实例 ID。

保留返回的 `i-…` 标识。在同一个项目的新会话中，把实际 ID 填入下一条请求。

> 接续 Trellis 实例 i-…，记录 Bob 也选择上午，然后封票并汇总。

实例数据位于工作项目的 `.trellis/instances/`。从子目录启动 Python 时，向 `Runtime` 传入相同的项目根目录。若 Skill 安装在项目外，将解析软链接后 `trellis/` 的父目录加入 Python 模块搜索路径。

## 通过 Python 使用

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

用 [单文件示例](reference/architecture.md) 编写自己的架构。假设工作项目中有 `counter.py`，在每个新 Runtime 中先 `import counter` 并调用 `runtime.register(counter)`，再通过 `runtime.activate("counter")` 启动或用 `runtime.open(instance_id)` 接续。通过 Agent 使用时，在请求中说明自定义模块的位置。

接口、并发和故障恢复见 [Python API](reference/runtime.md)。版本变化见 [变更记录](CHANGELOG.md)。

在 `trellis/` 目录执行 `python3.12 -B -m unittest` 运行测试。
