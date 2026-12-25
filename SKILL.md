---
name: trellis
description: 当用户明确要求使用 Trellis、指定 Trellis 架构、调用 $trellis，或要求查看、操作、接续已有 Trellis 实例时，通过 Python API 发现架构、读取状态并提交动作。
---

# 使用 Trellis

## 打开工作项目

以用户正在处理的项目根目录为 `project_root`。同一项目的实例保存在该目录的 `.trellis/instances/`。从子目录工作时，先定位项目根目录，再从那里用 Python 3.12 运行代码。

项目根目录下有 `trellis/` 包时，可以直接运行以下发现示例。

```python
from pathlib import Path
from trellis import Runtime

project_root = Path.cwd()
runtime = Runtime(project_root)
print(runtime.architectures())
```

包在其他位置时，将本文件路径记为 `skill_file`，在导入 Trellis 前执行 `import sys` 和 `sys.path.insert(0, str(Path(skill_file).resolve().parents[1]))`。`Runtime` 始终使用工作项目根目录。

## 选择或接续实例

- 用户给出实例 ID 时直接用 `instance = runtime.open(instance_id)`。需要查找时用 `runtime.instances()`，从多个候选中按目标核对。
- 新建时优先使用用户指定的架构。按需用 `runtime.architectures()` 查用途、`runtime.describe(name)` 查启动参数，然后用 `instance = runtime.activate(name, params)` 启动。
- 项目使用自定义架构时，先导入相应 Python 模块，在每个新 Runtime 中调用一次 `runtime.register(module)`，再启动或打开实例。
- 创建后立即输出并保留 `instance.id`。后续进程或其他调用者凭相同的项目根目录和实例 ID 接续，向用户交付进度时附上 ID。

## 推进工作

1. 用 `instance.context()` 读取当前摘要、架构说明和可用接口分组。
2. 按需用 `instance.describe()` 查看可用动作，已知动作名时直接用 `instance.describe(action)` 查参数、约束和示例。
3. 用 `instance.execute(action, params)` 提交动作，读取返回的 `result` 和 `revision`。根据目标、架构规则和最新状态自行选择执行方式与后续操作。

写入可能重试时，用 `from trellis import ExecutionOptions` 导入执行选项，首次调用就传入 `options=ExecutionOptions(request_id=...)`，重试复用原 ID 和参数。遇到修订冲突时重新读取状态。预演、并发和重放细节见 [Python API](docs/reference/runtime.md)。
