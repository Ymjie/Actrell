---
name: actrell
description: 当用户明确要求使用 Actrell、要求开发或指定 Actrell 架构、调用 $actrell，或要求查看、操作、接续已有 Actrell 实例时，用随 Skill 提供的命令发现或创建架构、读取状态并提交动作。
---

# 使用 Actrell

从工作项目根目录调用本文件同目录的 `run`。以下用 `actrell/run` 代指实际路径。从子目录调用时在子命令前加 `--project 项目根目录`。原生 Windows 用 `py -3 -X utf8 actrell/__main__.py`。需要 Python 3.10+，macOS、Linux 和 WSL 上启动器也能用 `uv` 获取 Python。

## 选择或接续

- 已有实例 ID 时用 `actrell/run context ID` 接续。需要找回时用 `actrell/run instances`，按目标核对。
- 新建时优先使用用户指定的架构。按需用 `actrell/run architectures` 发现架构，用 `actrell/run architectures 名称` 查启动参数与默认值。项目配置 `architectures.modules` 中的 Python 模块自动导入。用 `actrell/run config` 查看配置，临时注册在子命令前加 `--register 模块名`。
- 根据架构说明核对启动参数、约束与默认值。用 `actrell/run activate 架构名 'JSON对象'` 创建实例，无参数时省略 JSON。
- 保存返回的 `instance_id`，替换下文的 `ID`，交付进度时附上它。若返回 `context_error`，实例已创建，用该 ID 接续。

## 理解架构并推进

读取 `activate` 或 `context` 返回的 `instructions` 和当前摘要。结合用户目标、摘要中的指引和可用动作决定下一步。通过命令查询规则和读写实例，避免直接翻阅实现源码或原始存储。

- `actrell/run describe ID` 一次列出当前可用动作、参数和示例。只需一个动作时可指定其名称。要核对后续阶段的接口，用 `actrell/run architectures 架构名 --dev` 或随包索引中的模块页。用真实内容替换示例值。
- 用 `actrell/run execute ID 动作名 'JSON对象'` 提交动作。无参数时省略 JSON。根据 `result` 和 `revision` 继续推进，阶段改变或接班时按需刷新上下文。
- 输入和判断已齐时，在一次宿主调用中顺序执行相关命令。后一步使用前一步实际返回的标识，遇错即停。每条写命令独立提交。
- 可用 `--check` 预演写入。需重试时从首次写入起使用相同的 `--request-id` 和参数。用 `--expected-revision` 保护依赖当前状态的操作，冲突后重新读状态再决定。
- 用宿主提供的工具完成实际工作，遵守架构给出的操作、访问和信息传递限制。只提交真实结果。无法满足必要条件时保留进度并报告缺口。核对实际交付后再报告完成。

## 开发项目架构

用户要求开发架构，或现有架构与启动参数无法表达必要规则时，先读[内核契约](references/authoring.md)和[能力索引](references/capabilities.md)。按需求打开相应模块页。沿用业务动作时读[组合说明](references/composition.md)，可裁剪、扩展或多次挂载。自定义动作可调用原子、混用部件或从零编写。需要完整代码时参考[综合示例](references/examples/full-stack-release-approval.md)。

按[测试与登记](references/testing.md)在临时项目验证成功、关键拒绝、回滚和接续。通过后写入目标项目 `actrell_architectures/`，把模块路径合并到项目 `.actrell/config.json` 的 `architectures.modules`。安装目录只提供运行时与资料。核对自动注册，再在目标项目创建或接续正式实例。交付时说明模块路径、验证结果和实例 ID。
