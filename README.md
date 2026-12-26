# Actrell 5.0

Actrell 是面向 LLM 的可编程架构运行时。架构定义业务状态、能力和推进规则，Agent 按当前目标规划工作、设计提交字段并交付结果。运行时管理事务、持久化和恢复，调用者负责实际工作。

## 安装 Skill

在仓库根目录用当前提交打包。使用 Python 3.10 或更高版本。在 macOS、Linux 和 WSL 上，启动器找不到合适的解释器时会尝试通过 `uv` 获取。

```sh
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
```

压缩包顶层是可独立安装的 `actrell/` 目录，包含 `SKILL.md`、启动器、运行代码和 Agent 按需读取的 `references/`。将它解压到宿主的 Skill 目录，例如 Codex 的 `~/.agents/skills/`，或项目的 `.agents/skills/`。更新已有安装时替换整份旧目录，避免混入旧模块。日常开发可以把宿主的 `actrell` Skill 入口链接到本仓库的 `actrell/` 子目录。

仓库根目录的 README、`docs/`、`todo/`、`tests/` 和 `AGENTS.md` 供仓库使用。发布边界由上面的归档路径确定。`actrell/references/` 随 Skill 发布，因为 Agent 在开发项目架构时会读取它。

## 快速开始

在工作项目中使用 `$actrell`，或用实际安装路径运行下列命令。直接在源码仓库验证时，入口是 `./actrell/run`。

```sh
actrell_run="$HOME/.agents/skills/actrell/run"
"$actrell_run" architectures
"$actrell_run" instances
```

用 `architectures 名称` 读取启动契约，`activate 名称 'JSON对象'` 创建实例。保存 `instance_id`，`context ID` 接续。按需用 `propose ID JSON` 提出目标和动态提交契约。每轮 `advance ID` 检验并推动，`claim ID` 领取，按返回表单用 `submit ID 领取凭据 JSON` 提交。只有正式推进确认 `completed=true` 才完成并永久封存。用 `memory ID` 管理独立记忆。完整协议见[宿主指南](actrell/SKILL.md)。

在子命令前可加 `--project 路径`。原生 Windows 使用 `py -3 -X utf8 路径/actrell/__main__.py`。5.0 使用文件格式 2 和 SQLite ACT2，新项目采用新格式，旧数据需由创建它的版本读取。

## 在自己的项目开发

从[内核契约](actrell/references/authoring.md)和[能力索引](actrell/references/capabilities.md)选取需要的模块。按需查看[组合说明](actrell/references/composition.md)、[可运行的综合示例](actrell/references/examples/full-stack-release-approval.md)和[测试与登记模板](actrell/references/testing.md)。这些资料随安装包提供。可用 `architectures 名称 --dev` 与 `atoms [名称]` 核对实际安装。

Skill 安装目录提供运行时和资料。候选架构先在临时项目验证，正式模块存放在工作项目的 `actrell_architectures/`，模块路径合并到同一项目 `.actrell/config.json` 的 `architectures.modules`。在工作项目创建和接续实例，更新 Skill 时可整体替换安装目录。

## 仓库导航

| 路径 | 内容 |
| --- | --- |
| [actrell/](actrell/) | 可独立分发的 Skill 和 Python 运行时 |
| [actrell/architectures/builtins/](actrell/architectures/builtins/) | 内置架构定义及其私有共用实现 |
| [actrell/atoms/](actrell/atoms/) | 可复用的 Python 原子，模块自带契约、约束和示例 |
| [docs/](docs/) | 人读的 API、架构参考和变更记录 |
| [tests/](tests/) · [todo/](todo/) | 回归用例、开发计划和实测记录 |

项目配置与存储见 [Python 运行时](docs/reference/runtime.md)，自定义定义和组合见 [架构契约](docs/reference/architecture.md)。在仓库根目录用 `python3.12 -B -m unittest` 运行回归测试。
