# Trellis 使用指南

Trellis 把一次协作保存在一个工作项里。主会话指定目标和验收条件，成员按授权读取材料、回复或发布文件。直接上级核对并采纳结果，接班者用工作项 ID 继续处理。

| 我要做什么 | 从哪里开始 |
| --- | --- |
| 在空项目跑通一次交付 | [快速开始](#快速开始) |
| 分工、收件、采纳或接班 | [委派与接班](guides/delegation.md) |
| 核对来源、提交证据或签收文件 | [成果与签收](guides/delivery.md) |
| 编写角色、权限和协作策略 | [内置架构](reference/architecture.md) |
| 从 Python 执行任务或处理冲突 | [Python 请求接口](reference/runtime.md#python-请求接口) |
| 接入宿主、理解事务和恢复 | [运行时接口](reference/runtime.md) |
| 查看版本记录 | [版本记录](CHANGELOG.md) |

已收到成员任务时，直接按任务说明完成工作。只有接单入口时，在收到的完整命令后追加 `context --wait-bound 15`。

## 查询当前动作

`trellis --help` 提供 `hosts`、`architectures`、`discover` 和 `activate`。执行 `trellis --work ID --help` 查看当前架构支持的命令。两个团队架构都有 `review`，`shared-work` 还提供 `board` 和 `facts`。按命令追加 `--help` 查看参数，例如 `trellis --work ID review --help`。

`context` 按当前身份和阶段返回可用动作、缺少的参数和角色指引。JSON 参数支持 `-` 从标准输入读取。历史阶段的查询使用 `board --stage s1` 或 `receipts --stage s1`。复核、工作板和事实查询的返回值位于 `result`。

## 选择内置架构

| 架构 | 分工 |
| --- | --- |
| [solo](../architectures/solo) | 当前会话独立执行并自检。 |
| [delegated-work](../architectures/delegated_work) | 成员负责实施，主会话核对并采纳。交付版本须由本阶段的实施成员发布。 |
| [shared-work](../architectures/shared_work) | 主会话可并行实施，须采纳至少一名实施成员的交接。团队可用工作板、共享事实和可选的多级委派。[工作板与事实](guides/delegation.md#工作板与共享事实) |

两个团队架构均支持[独立复核](guides/delegation.md#独立复核)。

## 快速开始

需要 Python 3.12 和 POSIX 文件系统。在项目根目录下放置 `trellis/` 包，保留宿主适配器。下面用 Codex 的入口脚本和内置架构 `solo` 完成一次本地文件交付。[Codex 接入](reference/runtime.md#codex-项目接入)

### 配置项目

在项目根目录创建 `.trellis/config.json`。已有配置的项目可合并对应字段。

```json
{
  "schema_version": 2,
  "default_architecture": "solo"
}
```

下面的 `T` 是主会话命令的简写。`discover --detail` 列出架构和宿主限制，`architectures` 列出内置架构。

```sh
T() {
  trellis/hosts/codex/scripts/trellis --project "$PWD" "$@"
}
T architectures
T discover --detail
```

### 创建工作项

以下示例假设项目中已有 `inputs/list.csv`，交付目录 `delivery` 尚未创建。

```sh
T activate --outcome '交付一份清单副本' \
  --criterion '副本与原件逐字节一致' --expect list --delivery-dir delivery
```

从返回的 JSON 取 `work_id` 和 `workspace`，分别设为 shell 变量 `WORK_ID` 和 `WORKSPACE`。后续指南中的 `W` 都指这个工作项的主会话入口。

```sh
W() {
  T --work "$WORK_ID" "$@"
}
W add-input source inputs/list.csv --format csv/v1
cp inputs/list.csv "$WORKSPACE/list.csv"
cmp inputs/list.csv "$WORKSPACE/list.csv"
```

### 登记并签收

确认 `cmp` 核对成功后，登记副本及核对依据。首次登记的版本引用分别为 `source@1` 和 `list@1`。

```sh
W publish list list.csv --format csv/v1 --source source@1
W evidence '副本与原件逐字节一致' --basis 'cmp 核对一致' --ref list@1
W status --brief --deliver list@1
```

当 `content_ready` 为真，且 `gaps` 只缺签收回执时，执行签收和终验。最后一条命令返回 `status=complete`，文件位于 `delivery/list.csv`。

```sh
W deliver --request-id release-1 --ref list@1
W finish --delivery release-1
```

## 创建工作项时的选择

| 参数 | 用途 |
| --- | --- |
| `--architecture 名称 --by user` | 指定用户选择的架构。自动选择时，先取满足要求的项目默认架构，再尝试唯一可用项。 |
| `--constraint 约束` | 向参与者传递工作限制。 |
| `--criterion 条件` | 声明需要证据支持的条件，可重复，跨阶段有效。 |
| `--expect 名称` | 指定最终必须选中的成果名，可重复。 |
| `--delivery-dir 路径` | 约定签收位置。仅登记版本时可省略，终验使用 `finish --deliver 版本`。 |
| `--require 特性`、`--stage-require 特性` | 前者约束当前及后续阶段，后者只约束本阶段。可选特性见 `discover`。 |

`T discover` 列出每个架构支持的特性和当前宿主缺少的条件。两个团队架构都需要宿主允许委派。查看 `activate` 和 `context` 返回的 `guidance.next` 获取当前行动指引。[架构选择与命令](reference/architecture.md)

使用 `W context` 查看当前职责和可用动作。`W status` 查看进度与验收缺口。退出码 `0` 表示成功，`1` 表示验收、切换或交付存在缺口，或绑定等待超时，`2` 表示参数、权限、版本或状态冲突。

[开发守则](../AGENTS.md) · [运行时计划归档](../todo/archive/AGENT_COLLABORATION_RUNTIME_PLAN.md)
