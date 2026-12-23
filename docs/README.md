# Trellis 3.0

Trellis 只负责 Agent 协作。它将协作目标、阶段、会话、输入版本、交接成果和验收依据关联起来。协作架构规定谁能做什么、怎样分工、怎样验收。宿主提供工具并执行业务动作。

## 运行环境

Python 3.12 标准库，POSIX 文件系统。将 `trellis/` 包放到项目根目录，保留至少一个宿主适配器和一个协作架构。可以直接执行 `python3.12 -IBS trellis hosts`。本项目也提供 `bin/trellis`，解释器由 `TRELLIS_PYTHON` 或项目运行时提供。`--project` 默认为包的上级目录。

以下命令用 `T` 代表当前宿主的主会话入口。成员使用委派消息里的核心命令。使用 Codex 时，按其 Skill 安装并进入适配器脚本。[Codex 接入说明](../hosts/codex/SKILL.md) · [委派与接续](sessions.md) · [版本与交付](results.md)

```sh
T architectures
T discover
```

新项目可选 `.trellis/config.json`。`default_architecture` 设置项目默认架构，`architectures` 可指定额外架构目录，`hosts.<名称>.available` 可限制项目使用的宿主能力。[配置与架构接口](DESIGN.md)

```json
{"schema_version": 2}
```

## 创建目标

`discover` 返回已安装架构、项目默认值和宿主特性。新目标用 `activate --outcome '目标' --criterion '验收条件'`，返回持久的 `goal_id`、角色指引和可用动作。用户指定架构时加 `--architecture 名称 --by user`。省略架构时优先采用项目默认值，再尝试唯一安装项。`--constraint`、`--criterion` 和 `--expect 成果名` 均可重复。贯穿当前及后续阶段的用户硬条件用 `--require`，当前阶段专属条件用 `--stage-require`。角色、分工、复核与扩展命令以当前架构返回的 `instructions`、`actions` 和 `commands` 为准。

## 从原件到签收

以下示例在项目根目录执行，假定 `inputs/list.csv` 已存在，`delivery` 为新目录，且当前架构允许主会话发布。从第一条命令返回的 `goal_id` 和 `workspace` 分别取得 `G` 和 `W`。

```sh
T activate --outcome '交付一份原始清单副本' \
  --criterion '副本与原件逐字节一致' --expect list --delivery-dir delivery
```

```sh
T --goal "$G" add-input source inputs/list.csv --format csv/v1
cp inputs/list.csv "$W/list.csv"
cmp inputs/list.csv "$W/list.csv"
T --goal "$G" publish list list.csv --format csv/v1 --source source@1
T --goal "$G" evidence '副本与原件逐字节一致' --basis 'cmp 核对一致' --ref list@1
T --goal "$G" status --brief --deliver list@1
T --goal "$G" deliver --request-id release-1 --ref list@1
T --goal "$G" finish --check --delivery release-1
T --goal "$G" finish --delivery release-1
```

先确认 `content_ready` 为真。需要交付目录时，签收前的 `ready` 为假。`deliver` 原样复制，重新计算摘要并签收，落盘后由 `finish` 复查目录和内容。只需登记版本时，激活时省略交付目录，最后用 `finish --deliver list@1`。批量登记、多个文件和相对路径布局见[命令示例](results.md)。

## 接班和阶段交接

- `--goal ID context` 返回当前职责、输入、动作和角色指南。`context --brief` 取变化。`status` 看在途事项与验收缺口，`artifacts --ref 名称@版本` 点查归属和来源。需要完整声明、状态记录或文件路径时，在 `discover`、`status` 或 `artifacts` 后加 `--detail`。`team` 查绑定和交接。
- 接续已有工作时，主会话核对宿主实际会话和工具回执，用 `resume` 恢复。成员保留父会话给出的完整命令前缀，先执行 `context --wait-bound 15`。宿主支持的特性需结合现场工具和实际授权，用全局 `--available` 报告。`execution=proposal` 的建议由宿主执行，实际回执另外绑定。
- 用 `transition --check` 预检阶段切换，通过后按返回的修订提交，进入新阶段再读取 `context`。用 `status --stage s1` 和 `team --stage s1` 回查原阶段。架构扩展命令以原阶段的架构为准。[切换与接班命令](sessions.md)
- 纯查询成功退出 0。验收、切换、交付有缺口或等待绑定超时退出 1。参数、权限、版本或状态冲突退出 2。重试带上原请求 ID、相同参数和内容。

## 版本和扩展

本版使用公共 API 2、项目配置格式 2 和目标格式 2。框架只读写当前格式，遇到其他格式会在写入前拒绝。

[设计与扩展接口](DESIGN.md) · [开发约定](../CLAUDE.md) · [版本记录](PROGRESS.md)
