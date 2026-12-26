# Actrell 仓库维护

Actrell 是面向 LLM 的可编程架构运行时。让 Agent 靠随包 Markdown 和示例完成架构设计、测试和接续。开发接口以随包资料为入口，发现命令用于核对实际安装与项目配置。

## 变更落点

| 任务 | 维护入口与边界 |
| --- | --- |
| 接口、并发、事务、持久化 | [Kernel](actrell/kernel/)、[Runtime](actrell/runtime.py)、[存储](actrell/storage/)。保持业务和宿主无关。注册、发现和打开实例归 Runtime。 |
| 架构原文与约束 | [内置架构](actrell/architectures/)以 ARCHITECTURE.md 为入口。可添加 constraints.py 或 constraints 包。发现与缓存见 [Catalog](actrell/catalog.py)。 |
| 用户项目开发 | 从[创作手册](actrell/references/authoring.md)与[契约](actrell/references/contracts.md)开始。按需查看[约束](actrell/references/constraints.md)。按[测试指南](actrell/references/testing.md)验证后放入目标项目 actrell_architectures/。 |

- 架构原文只写业务。宿主说明、展示与纠错由 [Interaction](actrell/interaction/) 负责。内核输出结构化事实与契约，禁止依赖交互层。通用 Skill 只负责入口与循环。动态组织、必做事项和交付变更在同一事务里核对，Memory 保持独立。
- 以 tests/fixtures 中的三种自然语言组织做综合验收，并验证同版本实例的重放与跨会话接续。新实例使用当前格式。

## 资料与发布

- [README](README.md) 面向安装者和仓库读者。[发布入口](actrell/SKILL.md)只负责通用操作和按需路由。业务规则写入架构原文和可选约束。
- 按[交互维护手册](actrell/references/interaction.md)调整指导和呈现策略，增加冻结事实测试，记录真实调用的修正成本。
- 变更后从仓库根运行 `python3.12 -B -m tools.render_references`，核对随包链接、示例和实际发现结果。
- 仅归档 `actrell/`，见[安装说明](README.md#安装-skill)。随包链接必须在包内闭合。仓库 [docs](docs/) 放人读参考和变更记录，[tests](tests/) 放回归及夹具，[todo](todo/) 放计划和实测记录，[tools](tools/) 放维护工具。

## 开发与验证

以当前任务目标为准，自行判断实现方式和验证范围。默认只维护当前版本。现有设计挡路时，可以直接重构、替换或删除过时实现，按需重写测试、参考文档和变更记录。

- 日常用小任务验证。内核变更核对签名、回滚、重试、冲突和重开。架构变更覆盖业务拒绝与成功路径。约束变更覆盖版本隔离、预演和整体回滚。
- 从仓库根运行 `python3.12 -B -m unittest`。资料变更要能直接运行随包代码块。发布前核对支持的 Python 版本、归档内容和解压后独立项目的 CLI。
- 需要真实 Codex CLI 验证时，等主要改动完成后集中进行。默认使用 DeepSeek，在空项目安装归档，用区别于示例的小任务验证。记录读过的资料、命令、生成位置和重开结果。若必须读实现，定位并补齐对应公共契约。

## Git 版本管理

开始开发前检查 Git 状态。进行大规模重构前，先提交已有的阶段性成果，保留可回退的基线。

每完成一个可以独立验收的开发阶段，验证通过后主动提交。同步提交相关测试、文档和 todo 进度，注意检查新增文件，避免混入无关修改。

默认执行本地提交。推送远程仓库需要用户明确要求。完成任务时简要说明验证结果和提交号。
