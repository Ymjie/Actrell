# Actrell 仓库维护

Actrell 是面向 LLM 的可编程架构运行时。让 Agent 靠随包 Markdown 和示例完成架构设计、测试和接续。开发接口以随包资料为入口，发现命令用于核对实际安装与项目配置。

## 变更落点

| 任务 | 维护入口与边界 |
| --- | --- |
| 接口、并发、事务、持久化 | [Kernel](actrell/kernel/)、[Runtime](actrell/runtime.py)、[存储](actrell/storage/)。保持业务和宿主无关。注册、发现和打开实例归 Runtime。 |
| 公共状态规则 | [原子](actrell/atoms/)显式接收独立 JSON 分区。用语义不同的场景验证可独立使用、多次实例化且减少重复规则，再纳入公共库。 |
| 内置业务规则 | [内置定义](actrell/architectures/builtins/)和[注册表](actrell/architectures/registry.py)。各架构负责业务状态、限制、动作和指引。只有多个内置架构共享的业务约定放入 [support](actrell/architectures/builtins/support/)。 |
| 复用完整定义 | [组合实现](actrell/composition.py)和[组合契约](actrell/references/composition.md)。保持部件独立初始化，发现与执行共用可用条件，跨分区写入共享事务。 |
| 用户项目开发 | 从[内核手册](actrell/references/authoring.md)与[随包索引](actrell/references/capabilities.md)开始。按[测试指南](actrell/references/testing.md)在临时项目验证，再将模块放入目标项目 `actrell_architectures/`，合并该项目 `.actrell/config.json`，在目标项目创建或接续正式实例。 |

## 资料与发布

- [README](README.md) 面向安装者和仓库读者。[发布入口](actrell/SKILL.md)只负责通用操作和按需路由。内核、组合、测试手册各自只写稳定公共契约。具体能力名称、方法和业务规则归模块页，跨能力演示放入[综合示例](actrell/references/examples/full-stack-release-approval.md)。
- 原子在模块内声明契约、保证和可执行示例，架构声明依赖与扩展入口。变更后从仓库根运行 `python3.12 -B -m tools.render_references`，核对索引、签名与依赖。各模块页“使用边界”以下手写维护。删除或移动定义时同步处理旧页面。
- 仅归档 `actrell/`，见[安装说明](README.md#安装-skill)。随包链接必须在包内闭合。仓库 [docs](docs/) 放人读参考和变更记录，[tests](tests/) 放回归及夹具，[todo](todo/) 放计划和实测记录，[tools](tools/) 放维护工具。

## 开发与验证

以当前任务目标为准，自行判断实现方式和验证范围。默认只维护当前版本。现有设计挡路时，可以直接重构、替换或删除过时实现，按需重写测试、参考文档和变更记录。

- 日常用小任务验证。内核变更核对签名、回滚、重试、冲突和重开。原子变更跑独立场景。架构变更覆盖业务拒绝与成功路径。组合变更覆盖部件隔离、递归引用和整体回滚。
- 从仓库根运行 `python3.12 -B -m unittest`。资料变更要能直接运行随包代码块。发布前核对支持的 Python 版本、归档内容和解压后独立项目的 CLI。
- 需要真实 Codex CLI 验证时，等主要改动完成后集中进行。默认使用 DeepSeek，在空项目安装归档，用区别于示例的小任务验证。记录读过的资料、命令、生成位置和重开结果。若必须读实现，定位并补齐对应公共契约。

## Git 版本管理

开始开发前检查 Git 状态。进行大规模重构前，先提交已有的阶段性成果，保留可回退的基线。

每完成一个可以独立验收的开发阶段，验证通过后主动提交。同步提交相关测试、文档和 todo 进度，注意检查新增文件，避免混入无关修改。

默认执行本地提交。推送远程仓库需要用户明确要求。完成任务时简要说明验证结果和提交号。
