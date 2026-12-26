# Actrell

Actrell 让大模型 Agent 按一份 Markdown 描述的组织规则开展工作。你可以把验证过的规则编译一次，交给不同模型在多个项目里使用。每次任务独立保存分工、决定、成果和进度。

## 快速开始

[安装 Skill](#安装) 后，在任意业务项目中向支持 Skill 的宿主发出任务。

> $actrell 使用 research-brief 核对活动报名情况。报名台账显示已报名 19 人，场地记录显示限额 20 人。回答报名总数和是否满员，交付附依据的简报和实例编号。

内置调研架构已附运行定义。宿主可以直接启动，逐题登记证据并汇总。示例应得到“已报名 19 人，尚余 1 个名额”。下次会话提供实例编号即可查阅结果或接续未完成的任务。

另一个内置架构 [quorum-vote](actrell/architectures/quorum-vote/ARCHITECTURE.md) 演示如何用 Python 核对改票、有效人数和封票结果。

## 安装

准备可用的 Python 3.10+ 和 [Actrell 归档](#构建与发布)。以下以支持 `~/.agents/skills` 的宿主为例，在归档所在目录执行。

```sh
mkdir -p ~/.agents/skills
tar -xzf actrell.tar.gz -C ~/.agents/skills
~/.agents/skills/actrell/run architectures
```

启动器从 `PATH` 或 `uv` 查找满足运行要求的解释器。也可以用 `python3 ~/.agents/skills/actrell/__main__.py architectures`。宿主使用其他 Skill 目录时，将包解压到对应位置。

后续命令中的 `RUN` 代表安装目录里的 `run`。在业务项目根目录运行，或用 `RUN --project 项目路径` 指定项目。`RUN config` 显示实际的用户目录、架构库和项目存储。

纯 Shell 宿主按 [CLI 手册](actrell/references/cli.md) 完成整个业务循环。参数示例也可用 `RUN propose --help` 等子命令帮助查看。

## Agent 宿主接入

支持原生工具的宿主可注册 12 个 Actrell 工具。Python 直接调用 `actrell.tools.list_tools` 和 `call_tool`，本地 stdio MCP 通过独立的 Python 3.11+ 环境运行。CLI、Python 和 MCP 共用精简回执与修正模板。参见[安装命令与工具参数](actrell/references/tools.md)。

长材料和草稿由宿主保存为业务项目文件，Actrell 记录版本化相对路径和短字段。压缩上下文后用 RUN context ID 取回当前工作与提交模板。参见[文件交付与写入限制](actrell/references/tools.md#大材料与文件交付)。

## 架构与编译

| 对象 | 由谁决定 | 示例 |
| --- | --- | --- |
| 架构 Architecture | 作者用自然语言规定目标、职责、授权和验收条件 | 创业公司初始只有 CEO |
| 运行定义 Definition | 宿主 LLM 从原文提取声明式规则，内核验证，用户择优复用 | CEO 可以增设角色，创业方向由启动时提供 |
| 实例 Instance | 每次委托独立形成的组织、业务状态和决定 | 一家公司开发软件，另一家经营咖啡店 |
| 工作 Work | 宿主根据当前事实提出的具体任务和提交契约 | 核算单杯成本，提交明细与依据 |

编译保留原文赋予的自由度。部门、分工、工作数量和交付形式可以在运行中决定。不同模型可以编译同一份架构，日常执行时直接复用选定版。

## 创建和分享架构

默认个人架构库位于 `~/.actrell/architectures/`。只需在其中创建一个目录和一份原文。

```sh
mkdir -p ~/.actrell/architectures/startup
cat > ~/.actrell/architectures/startup/ARCHITECTURE.md <<'EOF'
成立一家初始只有 CEO 的公司。CEO 根据用户给出的创业方向自主组建团队、制定制度、开展业务、调整方向并最终交付成果。
EOF
~/.agents/skills/actrell/run architectures user/startup
```

现在可以在不同业务项目中用 `$actrell 使用 startup` 指定创业方向。首次正式启动时，宿主提交定义和本次输入，校验通过后自动固定首版。

需要确定性校验时，在原文旁添加 `constraints.py` 或 `constraints/` 包。发现架构时可以先查看来源、原文和代码清单。外部 Python 在宿主进程执行，用户核对代码及版本后用 `RUN trust user/startup --version VERSION` 授权。原文或代码变化后需重新授权。详见[架构创作](actrell/references/authoring.md)与[约束回调](actrell/references/constraints.md)。

### 多个架构库

把单个架构目录复制到个人库即可安装。也可以将团队和社区架构分别维护在独立 Git 仓库，在用户级 `~/.actrell/config.json` 中登记。

```json
{
  "libraries": {
    "company": "~/architecture-libraries/company",
    "community": "~/architecture-libraries/community"
  }
}
```

默认库为 `builtin` 和 `user`。名称唯一时可用 `startup`，同名时用 `user/startup` 或 `company/startup` 选择来源。`ACTRELL_HOME` 可以替换整个用户数据根目录。

### 预编译与选版

1. 用 `RUN compile NAME` 获取原文和契约，交给宿主生成候选。多次编译可保留不同结果。
2. 用 `RUN definitions NAME` 查看候选，附加 `--diff ID1 ID2` 比较角色、输入、权限及交付条件。
3. 用 `RUN activate NAME 输入JSON --definition-id ID --trial` 让多个版本分别接受相同委托。`RUN trials` 可查看试跑结果。
4. 用 `RUN definitions NAME --select ID` 选定日常默认版本。用 `--export ID --output 目录` 导出精选版 `DEFINITION.json`，随原文和可选约束分享。

启动优先使用显式指定的版本，其次是本地选定版和随包精选版。只有原文时由宿主首次编译。详见[编译、比较与发布](actrell/references/compilation.md)。

## 运行与接续

所有架构共用八个接口。CLI 和 Python API 使用相同的契约与回执语义。

| 接口 | 用途 |
| --- | --- |
| `architectures` | 发现架构、运行定义和启动要求 |
| `activate` | 绑定本次输入并创建实例 |
| `advance` | 推进队列，检查验收缺口和整体完成状态 |
| `propose` | 组织工作、调整角色和资源、登记业务事实与交付候选 |
| `claim` | 领取就绪工作，取得执行要求和提交模板 |
| `submit` | 提交成果、判断或工作控制请求 |
| `context` | 查看运行事实，按引用展开资料和操作契约 |
| `memory` | 维护独立的 Markdown 记忆 |

启动或接续时根据当前状态提出工作，使用 `advance` 推进后按 `ready` 领取。按 forms 填提议，按 claimable 选择领取人。首次领取冻结角色和提交契约。宿主自行执行或分派，提交后继续推进。取消工作仍需处理关联的必做事项，新增成果可能使交付候选失效。

**只有正式 `advance` 返回 `completed: true` 才确认完成并永久封存。** 预演通过 `would_complete` 展示预计结果。按 `deliverables` 核对 `delivered_results`，缺失的编号用 context 单独读取。

用 `RUN instances` 找回业务实例，用 `RUN context ID` 接续。有记忆编号时加 `--memory M`。业务决定写入正式状态，个人计划和交接说明写入 Memory。参见[宿主指南](actrell/SKILL.md)和[数据契约](actrell/references/contracts.md)。

## 系统设计

```mermaid
flowchart TD
    Host[宿主 LLM] <--> API[CLI / Python API]
    Host <--> MCP[本地 MCP] <--> Tools[Python 工具目录]
    Tools <--> Runtime
    API <--> Runtime[Runtime / Instance]
    Architecture[Architecture · 原文与可选约束] --> Catalog[架构库与编译产物]
    Catalog -->|运行定义与代码快照| Runtime
    Runtime -->|正式请求| Kernel[Kernel · 校验与状态转换]
    Kernel <-->|原子事务| Storage[Storage · File / SQLite]
    Kernel -->|结构化事实| Runtime
    Runtime -->|事实副本| Interaction[Interaction · 上下文与模板]
    Interaction -->|宿主回执| Runtime
```

[架构发现](actrell/catalog.py)与[编译产物](actrell/definitions.py)管理可复用资产。[内核](actrell/kernel/)判定操作合法性和完成条件，[存储](actrell/storage/)持久化正式状态。[交互层](actrell/interaction/)根据事实生成说明和修正模板。交互版本独立于架构、契约和编译产物，重放请求时按当前说明呈现原始事实。

## 配置与持久化

| 位置 | 保存内容 |
| --- | --- |
| 用户目录 `architectures/` | 个人架构原文、可选约束和精选定义 |
| 用户目录 `definitions/`、`trust.json` | 共享候选、编译来源、选版历史和本机授权 |
| 用户目录 `trials/` | 可接续的独立试跑实例 |
| 业务项目 `.actrell/` | 项目配置、实例快照、工作、成果和记忆 |

项目可以通过 `.actrell/config.json` 配置存储。默认配置如下。

```json
{"storage":{"backend":"auto","path":".actrell/instances","timeout_ms":5000}}
```

`auto` 沿用已有后端。新路径在支持文件锁和目录同步的 POSIX 系统优先使用 `file`，其他环境使用 `sqlite`。切换默认版、移动或卸载架构后，旧实例按创建时的快照接续，外部代码仍受版本授权约束。

## 开发与测试

从源码仓库根目录运行资料检查和完整测试。

```sh
python3 -B -m tools.render_references
python3 -B -m unittest
```

[测试集](tests/)覆盖独立安装、并发、事务、授权和跨项目运行。架构开发可从[可运行的 Python 示例](actrell/references/testing.md)开始。调整模型看到的内容见[交互维护手册](actrell/references/interaction.md)。

## 构建与发布

在源码仓库根目录仅归档已提交的 `actrell/`。

```sh
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
```

发布前在独立用户目录和空项目中验证架构发现、编译、试跑、接续和交付。版本与存储格式见[变更记录](docs/CHANGELOG.md)。
