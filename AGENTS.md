# Trellis

## 项目定位

Trellis 是面向 LLM 的可编程架构运行时。开发者定义架构，Trellis 维护架构及实例状态，Agent 根据用户目标自主决定如何推进工作。

## 核心设计原则

- 内核保持业务无关、宿主无关，只处理通用接口契约、状态事务、并发和持久化。Runtime 提供架构注册、发现和实例管理。
- 每个架构独立定义状态、动作、业务规则和使用说明，通过公共 Python 契约接入。业务记名和成果引用由架构按需表达。
- 让 Agent 通过 `context()` 和 `describe()` 按需了解架构，接口发现与执行共用可用条件。执行方式和实际文件操作由调用者负责。
- 原子用法和示例由各自模块提供，架构依赖由架构声明提供。用 `python3.12 -B -m tools.render_references` 从开发发现接口更新随包索引和接口页，各页“使用边界”以下由模块作者维护。通用指南只讲稳定契约。
- 优先减少上下文、操作次数和开发复杂度。先设计可以独立验证的状态规则，再用不同场景检验其复用性。原子是显式接收局部 JSON 状态的 Python 能力。架构组合原子、定义业务语义，也可直接复用完整架构。只有跨场景复用且能减少重复规则的能力才进入公共原子库。

## 从哪里开始

| 任务 | 入口 |
| --- | --- |
| 了解项目 | [项目入口](README.md) |
| 理解运行时 | [runtime.py](trellis/runtime.py)、[kernel/](trellis/kernel/)、[Python API](docs/reference/runtime.md) |
| 编写架构 | [架构契约](docs/reference/architecture.md)、[最小计数器](tests/cases/counter.py) |
| 复用、组装或派生架构 | [编写指南](trellis/references/authoring.md)、[组合契约](docs/reference/architecture.md#复用已有架构) |
| 修改内置架构 | [architectures/](trellis/architectures/)、[业务规则](docs/reference/builtins.md) |
| 通过 Agent 使用 Trellis | [SKILL.md](trellis/SKILL.md) |
| 查看当前开发任务 | [todo/](todo/) |

`trellis/` 是 Skill 的发布目录。向 Agent 提供的按需指引放在 `trellis/references/`，仓库阅读材料放在 `docs/`。

## 开发与验证

以当前任务目标为准，自行判断实现方式和验证范围。默认只维护当前版本。现有设计挡路时，可以直接重构、替换或删除过时实现，按需重写测试、参考文档和变更记录。

日常验证使用小任务。在仓库根目录用 `python3.12 -B -m unittest` 运行回归测试。需要真实 Codex CLI 验证时，等本轮大部分改动完成后集中进行。默认使用 DeepSeek，选择耗时短、token 消耗低、直接覆盖本次改动的任务。

## Git 版本管理

开始开发前检查 Git 状态。进行大规模重构前，先提交已有的阶段性成果，保留可回退的基线。

每完成一个可以独立验收的开发阶段，验证通过后主动提交。同步提交相关测试、文档和 todo 进度，注意检查新增文件，避免混入无关修改。

默认执行本地提交。推送远程仓库需要用户明确要求。完成任务时简要说明验证结果和提交号。
