# Trellis

Trellis 是面向 LLM 的可编程架构运行时。开发者用 Python 定义架构的状态和操作。调用者选择架构、启动实例，凭实例 ID 读取状态和提交动作。一个架构可以同时运行多个独立实例。

运行时只依赖 Python 3.10 及以上版本的标准库。新项目在 macOS、Linux 或 WSL 上优先使用 POSIX 文件锁和原子替换。缺少 POSIX 支持时自动选择 Python 自带的 `sqlite3` 模块。原生 Windows 可直接运行 `py -3 -X utf8 trellis/__main__.py instances`。

`run` 按 `PATH` 目录顺序查找兼容的 `python3`、`python` 或带版本号的解释器（如 `python3.11`）。找不到时会尝试用 `uv` 获取，首次可能需要联网下载。此过程跳过工作项目的依赖同步。如果返回 `PythonUnavailable`，请提供兼容的 Python 或检查 `uv` 能否获取解释器。

## 通过 Agent 使用

一份 [Skill](../SKILL.md) 可以供多个项目共用。将 `trellis/` 目录放到 Agent 的用户级 Skill 目录，例如 Codex 的 `~/.agents/skills/trellis/`。保留 `run` 的可执行权限。在各项目根目录运行 `~/.agents/skills/trellis/run instances` 即可查看各自的实例。

从源码分发时，在 Trellis 仓库根目录执行以下命令，从当前提交打包运行所需文件。将压缩包解到目标 Agent 的 Skill 目录即可。

```sh
git archive --prefix=trellis/ -o trellis.tar.gz HEAD SKILL.md references run __init__.py __main__.py runtime.py project.py project_modules.py kernel storage composition.py atoms architectures
```

也可以只为单个项目安装。下文假设工作项目根目录下有 `trellis/` 包。以 Codex 为例，在工作项目根目录创建项目级发现入口。Claude Code 可以将同一份包放入 `.claude/skills/trellis/`。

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

需要独立分析时，可以这样描述目标。

> 用 Trellis 的 independent-consensus 复核 8、5、7 三笔费用的总额。可以创建独立工作会话。给我结论和双方的依据。

主 Agent 根据架构说明和当前指引选择原生工具。独立分析由主 Agent 分发任务并收件，委派工作可按需转发单份任务，共享工作允许成员直接接续实例。查看[三个架构的工作方式](reference/builtins.md#delegated-work)。

## 由 Agent 开发架构

当现有定义无法表达必要的约束时，Agent 会按需读取[编写指南](../references/authoring.md)，在项目内派生、组合或新建架构。可以要求它尝试以下任务。

> 用 Trellis 组织方案投票。达到两票且没有待核实的问题时才能封票，封票后只能查看。选项是 A 和 B，先登记一条待核实的预算问题。

`trellis/run architectures 名称 --dev` 查看原始定义、引用路径与动作签名。`trellis/run atoms` 和 `trellis/run atoms 名称` 查询原子的 Python 接口、局部状态和使用示例。架构可以直接调用原子，也可以用 `Part` 引用完整架构。省略整个 `architectures/` 可以只分发原子和运行时。也可以同时省略 `atoms/`，使用独立项目定义。按引用组合的项目需提供所引用的模块和版本。

## 直接运行命令

Agent 使用 Skill 目录里的 `run`。每条命令自动打开工作项目，返回 JSON。已知架构和参数时可以直接创建实例。

```sh
trellis/run architectures
trellis/run architectures vote
trellis/run activate vote '{"choices":["上午","下午"],"quorum":2}'
```

创建时会返回实例 ID 和当前上下文。把下面的 `ID` 换成返回的 `instance_id`。新会话可以用 `trellis/run instances` 找回 ID，用 `trellis/run context ID` 读取最新摘要。如果创建后生成摘要时返回 `context_error`，实例已经保存，修复后可凭同一个 ID 接续。

```sh
trellis/run describe ID cast
trellis/run execute ID cast '{"voter":"Alice","choice":"上午"}'
trellis/run execute ID cast '{"voter":"Bob","choice":"上午"}'
trellis/run execute ID close
```

用 `describe ID` 查看当前可用动作。`activate` 和 `execute` 的参数是 JSON 对象，传 `-` 可从标准输入读取。执行时可加 `--check` 预演写入、`--request-id` 指定重试标识、`--expected-revision` 校验修订号。参数或业务校验失败时，命令向标准错误输出错误详情并以非零状态退出。

默认数据路径是项目的 `.trellis/instances`。Skill 安装在项目外时，直接用它的实际路径调用 `run`。从子目录调用时指定项目根目录，例如 `../trellis/run --project .. instances`。当前 Python 满足版本要求并能导入包时，也可以用 `python3 -m trellis` 代替 `trellis/run`。

## 项目配置

在项目根目录运行 `trellis/run config` 查看生效配置。默认配置适合小项目。需要快速列举实例或频繁重放请求时，可在首次创建实例前将以下内容写入 `.trellis/config.json`。

```json
{
  "storage": {"backend": "sqlite", "path": ".trellis/instances", "timeout_ms": 5000},
  "architectures": {
    "builtins": ["solo", "vote", "delegated-work", "shared-work", "independent-consensus"],
    "defaults": {
      "vote": {"quorum": 2},
      "delegated-work": {"independent_review": true}
    }
  }
}
```

所有字段都可省略。只需启用 SQLite 时，写入 `{"storage":{"backend":"sqlite"}}` 即可。已有数据采用原路径对应的后端。切换时请为新数据指定独立路径，原实例继续通过原路径访问。详见[存储配置](reference/runtime.md#存储配置)。

上例启用五个内置架构，默认两票封票、委派工作独立复核。用 `trellis/run architectures vote` 可以看到生效后的启动参数。创建时显式传入的参数优先。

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
| [independent-consensus](reference/builtins.md#independent-consensus) | 主 Agent 分发两份独立分析任务，收齐后公开并按分歧组织讨论 |

用[单文件示例](reference/architecture.md) 在项目根目录创建 `counter.py`。在 `.trellis/config.json` 的 `architectures` 中加入 `"modules": ["counter"]`。CLI 和 Python 首次发现或使用架构时会自动导入这些模块并执行模块代码。

```sh
trellis/run config
trellis/run architectures counter
trellis/run activate counter '{"value":10}'
trellis/run execute ID increment '{"amount":5}'
```

临时使用其他模块时，可以在单次调用中用 `--register` 显式注册。

```sh
trellis/run --register counter activate counter '{"value":10}'
trellis/run --register counter execute ID increment '{"amount":5}'
```

接口、并发和故障恢复见 [Python API](reference/runtime.md)。版本变化见 [变更记录](CHANGELOG.md)。

在源码仓库根目录执行 `python3 -B -m unittest` 运行测试。CLI 子进程使用同一版本的 Python。
