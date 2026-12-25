---
name: trellis
description: 当用户明确要求使用 Trellis、指定 Trellis 架构、调用 $trellis，或要求查看、操作、接续已有 Trellis 实例时，用随 Skill 提供的命令发现架构、读取状态并提交动作。
---

# 使用 Trellis

从工作项目根目录直接运行本文件同目录的 `run`。下文以 `trellis/run` 为例，Skill 在其他位置时换成实际路径。从子目录调用时，在子命令前加 `--project 项目根目录`。命令返回 JSON。运行 `trellis/run config` 查看项目的生效配置、存储路径和后端。

在原生 Windows 上用 `py -3 -X utf8 trellis/__main__.py` 代替 `trellis/run`，使用带 `sqlite3` 的 Python 3.10+。项目可在 `.trellis/config.json` 中选择存储后端，默认自动选择。

在 macOS、Linux 或 WSL 中，`run` 自动选择本机的 Python 3.10+，找不到时尝试用 `uv` 获取。若返回 `PythonUnavailable`，告知用户需要在 `PATH` 中提供兼容的 Python，或让 `uv` 能获取解释器。

## 选择或接续实例

用户给出实例 ID 时，直接用 `trellis/run context ID` 接续。需要查找时用 `trellis/run instances`，按目标核对候选实例。

新建时优先使用用户指定的架构。按需列出架构、查启动参数。已知架构和参数时直接执行 `activate`。

```sh
trellis/run architectures
trellis/run architectures vote
trellis/run activate vote '{"choices":["上午","下午"],"quorum":2}'
```

`activate` 和 `context` 都返回 `instance_id`、修订号、摘要、架构说明和可用分组。用实际的 `instance_id` 替换命令中的 `ID`，向用户交付进度时附上它。

项目配置的架构启动默认值会显示在 `architectures 名称` 的 `inputs` 中。已授权的自定义模块自动注册。临时使用可信模块时，在子命令前加 `--register 模块名`，例如 `trellis/run --register counter activate counter`。

用 `trellis/run config` 核对 `architectures.modules`、`trusted_modules` 和 `pending_modules`。用户明确授权当前项目的模块名单后，用 `trellis/run trust` 保存授权，后续调用会执行这些模块的 Python 代码。用 `trellis/run untrust` 撤销该项目的授权。

## 推进工作

- 用 `trellis/run describe ID` 查看当前可用动作。已知动作名时直接用 `trellis/run describe ID cast` 查参数和示例。
- 用 `trellis/run execute ID cast '{"voter":"Alice","choice":"上午"}'` 提交动作。无参数时省略 JSON，例如 `trellis/run execute ID tally`。根据用户目标、架构说明、返回的 `result` 和 `revision` 决定下一步。
- 写入可能重试时，首次执行就加 `--request-id 请求标识`，重试复用原标识和参数。用 `--check` 预演写入，`--expected-revision 修订号` 检查并发冲突。遇到修订冲突时重新读取上下文。

## 按轮协作

当架构提供 `round_plan` 时，先读 `context` 中的 `requirements`。只报告宿主实际能提供的能力。缺少 `required` 中的能力时，保留实例 ID 并报告 `missing`。`preferred` 中的能力可按需使用。

由可信宿主持有实例，仅向每个工作会话发送它的 `assignment`。`isolated` 要求独立上下文、指定输入和独立交付，`managed` 由架构控制材料与结果分发。宿主须限制直接通信、共享文件、历史上下文和完整的 Trellis 访问。`open` 允许自由交流。按实际执行回执提交，收齐后公开。发现受控轮次通信违规时用 `report_violation` 报告轮号与原因。
