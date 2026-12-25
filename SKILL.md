---
name: trellis
description: 当用户明确要求使用 Trellis、指定 Trellis 架构、调用 $trellis，或要求查看、操作、接续已有 Trellis 实例时，用随 Skill 提供的命令发现架构、读取状态并提交动作。
---

# 使用 Trellis

从工作项目根目录调用本文件同目录的 `run`。以下用 `trellis/run` 代指实际路径。从子目录调用时在子命令前加 `--project 项目根目录`。原生 Windows 用 `py -3 -X utf8 trellis/__main__.py`。需要 Python 3.10+，macOS、Linux 和 WSL 上启动器也能用 `uv` 获取 Python。

## 选择或接续

- 已有实例 ID 时用 `trellis/run context ID` 接续。需要找回时用 `trellis/run instances`，按目标核对。
- 新建时优先使用用户指定的架构。按需用 `trellis/run architectures` 发现架构，用 `trellis/run architectures 名称` 查启动参数与默认值。项目配置 `architectures.modules` 中的 Python 模块自动导入。用 `trellis/run config` 查看配置，临时注册在子命令前加 `--register 模块名`。
- 创建前核对启动参数、材料可见范围和交付格式。优先只填必需参数和用户指定的条件。例如 `trellis/run activate delegated-work '{"outcome":"核算账单"}'`，该架构要求独立复核时加 `"independent_review":true`，需要版本化成果时才设置 `expected`。
- 保存返回的 `instance_id`，替换下文的 `ID`，交付进度时附上它。若返回 `context_error`，实例已创建，用该 ID 接续。

## 理解架构并推进

读取 `activate` 或 `context` 返回的 `instructions` 和当前摘要。结合用户目标、`context.collaboration`（如有）和当前可用操作决定下一步。通过命令查询规则和读写实例，避免直接翻阅实现源码或原始存储。

- `trellis/run describe ID` 列出当前动作，`trellis/run describe ID 动作名` 查看具体参数和示例。用真实内容替换示例值。
- 用 `trellis/run execute ID 动作名 'JSON对象'` 提交动作。无参数时省略 JSON。根据 `result` 和 `revision` 继续推进，阶段改变或接班时按需刷新上下文。
- 可用 `--check` 预演写入。需重试时从首次写入起使用相同的 `--request-id` 和参数。用 `--expected-revision` 保护依赖当前状态的操作，冲突后重新读状态再决定。

## 组织协作

按架构说明判断谁执行、谁能访问实例、哪些材料可以传递以及何时公开。用宿主原生工具组织真实工作会话。可选分工时权衡独立性和成本，简单任务优先自行完成。要求独立分析或复核时，交给符合条件的其他真实参与者，禁止用多个署名代替。

- 受控协作时转发单份任务，保留职责、允许的输入、文件范围和交付格式。独立会话从空白上下文开始，避免继承主会话。仅主 Agent 持有实例时，明确禁止成员访问实例及原始存储。按架构指定的路径和时机交流，交付时只使用允许公开的信息。
- 允许共享工作时，可给成员项目位置、命令路径、实例 ID 和职责，按架构约定直接接续或由主 Agent 代办。将影响后续工作的事实、决定和成果及时登记到实例。
- 按实际返回的结果和身份提交。无法满足必要条件时保留进度并报告具体缺口。发现违规时按架构提供的动作处理。核对验收条件和实际交付后再向用户报告结果。
