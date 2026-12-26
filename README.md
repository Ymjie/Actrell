# Actrell

Actrell 是面向大模型 Agent 的架构运行时。用一份 Markdown 写下团队的目标、权限和交付要求，Agent 就能据此组织工作。Actrell 保存每次任务的进展、决定与成果，让下一次会话可以从同一份记录继续。

## 核心理念

筹办活动时，每场的人数和库存都可能变化。如果仓库记录和到货单对不上，还得临时安排复核。你可以把每场都适用的规则写成架构，让 Agent 按当场情况安排工作。

| 概念 | 回答的问题 | 物资清点示例 |
| --- | --- | --- |
| 架构（Architecture） | 每次任务都遵守什么规则？ | 清单要列出缺口和计算依据 |
| 实例（Instance） | 这次任务目前有哪些事实和决定？ | 预计到场 18 人，仓库有 12 把椅子 |
| 工作（Work） | 接下来谁要做什么，交回什么？ | 核对到货单，提交可用数量和来源 |

架构可以只规定目标，也可以限定角色、并发名额和验收条件。宿主 Agent 在授权范围内决定如何分工、执行、复核和交付。

## 快速开始

[安装](#安装)后，在目标项目根目录创建一个名为 `supplies` 的架构。下面的文件就是完整的架构原文。

```sh
mkdir -p actrell_architectures/supplies
cat > actrell_architectures/supplies/ARCHITECTURE.md <<'EOF'
根据活动人数和现有物资，自主安排清点。发现数量冲突时先核实。交付一份补购物资清单，列出每项缺口和计算依据。
EOF
.agents/skills/actrell/run architectures supplies
```

命令返回的 `original` 应与文件正文一致。在支持 Skill 的宿主中发出任务。

> $actrell 使用 supplies 为 18 人的活动清点物资。每人需要一把椅子和一支笔。现有椅子 12 把、笔 20 支。完成后给我补购清单和实例编号。

预期清单为椅子补购 6 把，笔补购 0 支。宿主还应取得正式 `advance` 的 `completed: true` 回执。以后换一场活动，只需提供新的人数和库存。

## 安装

需要 Python 3.10 或更高版本。使用发布包或[从源码构建](#构建与发布) `actrell.tar.gz`，将归档放在目标项目根目录，在该目录执行以下命令。

```sh
mkdir -p .agents/skills
tar -xzf actrell.tar.gz -C .agents/skills
.agents/skills/actrell/run architectures
```

新项目应列出 `quorum-vote` 和 `research-brief`。启动器从 `PATH` 查找 Python，也可通过 `uv` 启动。原生 Windows 可在解压后运行 `py -3 -X utf8 .agents/skills/actrell/__main__.py architectures`。

## 基本使用

宿主 LLM 读取 [Skill 指南](actrell/SKILL.md)，通过 CLI 或 Python API 操作实例。CLI 的完整前缀是 `.agents/skills/actrell/run`。Python 中用 `Runtime` 发现和启动架构，用返回的 `Instance` 操作单次任务。参见[可运行的 Python 示例](actrell/references/testing.md)。

| 接口 | 何时使用 |
| --- | --- |
| `architectures` | 列出架构，或按名称查看原文、提取指导与已登记定义 |
| `activate` | 核对定义，绑定本次输入并创建实例 |
| `advance` | 推进排队工作，检查缺口、可用操作和整体完成状态 |
| `propose` | 提出工作，调整组织，登记业务事实、决定、必做事项或交付候选 |
| `claim` | 领取就绪工作，取得执行要求、材料、提交模板和领取凭据 |
| `submit` | 提交成果或判断，也可标记受阻、恢复、释放或取消工作 |
| `context` | 读取实例摘要，按引用展开记录或查看当前操作契约 |
| `memory` | 创建、读取或更新一份带独立版本的 Markdown 记忆 |

**接续已有任务**时，用 `instances` 找回实例编号，再用 `context ID` 查看进度。有交接记忆时用 `context ID --memory M` 同时读取。`ID` 和 `M` 分别替换为实例编号和记忆编号。

## 架构开发

项目架构放在 `actrell_architectures/<名称>/ARCHITECTURE.md`，目录名在项目和内置架构中应当唯一。原文可以是一段自然语言。写清需要保证的业务条件，把允许临场决定的部分留给宿主。

- **用 Markdown 描述协作。** 调研可以从一个主题出发，也可以要求逐题回答。遇到争议时，主控者再安排独立核验。见[调研组织原文](actrell/architectures/research-brief/ARCHITECTURE.md)。
- **用 Python 强制检查。** 例如封票时核对有效人数、改票和每个候选项的票数。在原文旁添加 `constraints.py` 或以 `constraints/__init__.py` 为入口的包，按需实现回调。见[投票原文](actrell/architectures/quorum-vote/ARCHITECTURE.md)和[计票约束](actrell/architectures/quorum-vote/constraints.py)。

首次启动时，宿主从原文提取可复用的运行定义，把本次人数、库存等实际值作为启动输入。先用 `activate --check` 核对提取结果，再正式登记。相同版本的定义可在项目内复用。发现提取偏差时，可按当前定义修订号重新登记。详见[架构创作手册](actrell/references/authoring.md)。

## 运行机制

1. **启动和规划。** 宿主通过 `architectures` 了解架构，调用 `activate` 创建实例，再用 `advance` 读取目标、现有组织、资源和验收缺口。
2. **创建和领取。** 宿主按需增设角色、登记可复用的工作类型，或直接提出一次性工作。`propose` 后调用 `advance`，待依赖满足且有名额时再 `claim`。首次领取冻结生效的角色与提交契约。
3. **执行和修正。** 宿主自行执行或分派工作，凭领取标识调用 `submit` 提交结果。收到拒绝时按字段路径与修正模板调整。通过后再次 `advance`，空出的名额可以继续分配。
4. **验收和封存。** 固定交付由指定类型的成果形成候选。开放交付由宿主选择一份或多份成果并说明依据。追加调查、成果替换或复核退回可能使候选失效，宿主按最新事实重新确认。

每份工作的**提交契约**规定结果需要哪些字段、类型和约束。例如清点工作可要求“缺口”为非负整数、“依据”为必填文本。内核合并架构、角色、工作类型和本次工作的要求，自动校验数据。宿主负责判断依据能否支持结论。

工作取消后，关联的必做事项仍需处理。只有正式 `advance` 返回 `completed: true` 才确认实例已永久封存。预演用 `would_complete` 表示预计结果。封存后，按 `deliverables` 中的编号逐项取回成果，例如 `context ID --ref R1`。

## 系统设计

```mermaid
flowchart TD
    Host[宿主 LLM] <-->|统一操作与回执| API[CLI / Python API]
    API <--> Runtime[Runtime / Instance]
    Runtime -->|正式请求| Kernel[Kernel · 校验与状态转换]
    Architecture[Architecture · Markdown 与可选 Python] -->|运行定义与业务约束| Kernel
    Kernel <-->|原子事务| Storage[Storage · File / SQLite]
    Kernel -->|结构化事实或拒绝原因| Runtime
    Runtime -->|事务结束后的事实副本| Interaction[Interaction · 说明与展示]
    Interaction -->|上下文、模板与修正指导| Runtime
```

内核判定合法操作、字段约束和完成条件。交互层依据这些事实组织宿主看到的信息。架构内容、内核契约和交互层各自版本化。调整提示后，以相同的 `--request-id` 和参数重放实例写请求，会保留原修订号、领取凭据和成果引用，并使用当前交互说明。

## 项目结构

| 位置 | 职责 |
| --- | --- |
| [runtime.py](actrell/runtime.py) · [catalog.py](actrell/catalog.py) · [instance.py](actrell/instance.py) | 项目入口、架构发现与定义缓存、实例操作 |
| [kernel/](actrell/kernel/) · [storage/](actrell/storage/) | 契约与运行规则、事务、并发控制和持久化 |
| [interaction/](actrell/interaction/) · [guidance/](actrell/interaction/guidance/) | 发现、表单、上下文和纠错渲染，以及按语义标识加载的交互文字 |
| [architectures/](actrell/architectures/) · [references/](actrell/references/) | 内置架构及随包开发手册 |
| [tests/](tests/) · [tools/](tools/) | 回归测试、自然语言架构夹具和资料检查工具 |
| [docs/](docs/) · [todo/](todo/) | 变更记录、实施计划和实测记录 |

## 配置与持久化

在项目根目录执行 `.agents/skills/actrell/run config` 可查看实际配置。需要指定后端或存储位置时，编辑 `.actrell/config.json`。默认配置如下。

```json
{
  "storage": {
    "backend": "auto",
    "path": ".actrell/instances",
    "timeout_ms": 5000
  }
}
```

`auto` 优先沿用已有后端。新路径在支持文件锁和目录同步的 POSIX 环境优先使用 `file`，其他环境使用 `sqlite`。File 使用目录，SQLite 使用数据库文件。

每个实例绑定启动时的原文、运行定义和 Python 约束快照。约束代码在宿主进程中执行，只打开可信项目。正式业务状态、决策、工作和成果参与调度与验收。Memory 用来写交接说明和个人计划，按标识独立读取，清空记忆也不会改变正式判断。

## 开发与测试

从源码仓库根目录运行资料检查和完整回归。

```sh
python3.12 -B -m tools.render_references
python3.12 -B -m unittest
```

- **内核和存储**覆盖预演、事务回滚、并发冲突、请求重放、封存与跨进程重开。架构约束覆盖成功、拒绝和版本隔离。
- **交互层**用冻结的结构化事实验证说明和模板。检查内核依赖边界，并核对 CLI 与 Python 的回执语义。见[交互维护手册](actrell/references/interaction.md)。
- **真实宿主**在主要改动完成后集中验收。默认用 DeepSeek 驱动 Codex CLI，在空项目安装归档，用[自然语言架构夹具](tests/fixtures/)和内置架构执行新任务。宿主只读 Skill、架构原文和回执。记录调用、误填与修正、生成位置、跨会话接续和最终交付。需要查看实现才能继续的步骤，回到相应公共契约或交互指导补齐。

## 构建与发布

从源码仓库根目录打包已提交的 `actrell/`。

```sh
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
```

发布前在 Python 3.10 至 3.15 上运行回归，确认归档只含随包文件、链接在包内可达。按[安装步骤](#安装)在独立项目分别验证 File 和 SQLite，检查 CLI 能发现架构、创建实例、重开并交付。版本与存储格式变更见[变更记录](docs/CHANGELOG.md)。

## 参考资料

- 使用者可从[宿主指南](actrell/SKILL.md)查看启动、接续和操作循环。
- 架构作者可查阅[数据契约](actrell/references/contracts.md)、[约束回调](actrell/references/constraints.md)和[独立测试示例](actrell/references/testing.md)。
- 运行时开发者可对照[真实宿主验收记录](todo/ACTRELL_62.md)复现交互问题。
