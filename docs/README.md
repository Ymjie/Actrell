# Trellis · 架构 API 5

Trellis 用工作项（`WorkItem`）组织 Agent 协作。每个工作项记录预期结果、阶段、会话、输入版本、交接成果和验收依据。协作架构规定谁能做什么、怎样分工、怎样验收。宿主提供工具并执行业务动作。

## 运行环境

Python 3.12 标准库，POSIX 文件系统。将 `trellis/` 包放到项目根目录，保留至少一个宿主适配器和一个协作架构。可以直接执行 `python3.12 -IBS trellis hosts`。`--project` 默认为包的上级目录。

以下命令用 `T` 代表当前宿主的主会话入口。从项目根目录运行时可在 shell 中定义 `T() { trellis/hosts/codex/scripts/trellis "$@"; }`。成员使用委派消息里的核心命令。使用 Codex 时，按其 Skill 安装并进入适配器脚本。[Codex 接入说明](../hosts/codex/SKILL.md) · [委派与接续](sessions.md) · [版本与交付](results.md)

当前内置架构使用旧版契约，等待单独适配。先在项目的 `.trellis/config.json` 指定 API 5 架构目录。下面的配置使用仓库提供的独立测试夹具，假设 `trellis/` 位于项目根目录下。实际项目可换成自己的架构目录。`default_architecture` 设置项目默认架构，`architectures` 可指定额外架构目录，`hosts.<名称>.available` 可限制项目使用的宿主能力。[配置与架构接口](DESIGN.md)

```json
{"schema_version": 2, "architectures": "trellis/tests/catalog", "default_architecture": "basic"}
```

```sh
T architectures
T discover
```

## 创建工作项

`architectures` 和 `discover` 列出契约兼容的架构，`discover --detail` 也显示不兼容声明及其 API 版本。新工作项用 `activate --outcome '预期结果' --criterion '验收条件'`，返回持久的 `work_id`、角色指引和可用动作。用户指定架构时加 `--architecture 名称 --by user`。自动选择只考虑满足宿主能力和本次特性要求的兼容架构，优先取项目默认值，再尝试唯一可用项。用 `--constraint` 记录文字约束，`--criterion` 记录可核验条件，`--expect` 指定成果名。`--require` 和 `--stage-require` 接收 `discover` 所列的架构特性标识，如 `delegation`。前者适用于当前及后续阶段，后者仅适用于当前阶段。角色、分工、复核与扩展命令以当前架构返回的 `instructions`、`guidance`、`actions` 和 `extensions` 为准。

## 从原件到签收

以下示例在项目根目录执行，假定 `inputs/list.csv` 已存在，`delivery` 为新目录，且当前架构允许主会话发布。从第一条命令返回的 `work_id` 和 `workspace` 分别取得 `WORK_ID` 和 `WORKSPACE`。

```sh
T activate --outcome '交付一份原始清单副本' \
  --criterion '副本与原件逐字节一致' --expect list --delivery-dir delivery
```

```sh
T --work "$WORK_ID" add-input source inputs/list.csv --format csv/v1
cp inputs/list.csv "$WORKSPACE/list.csv"
cmp inputs/list.csv "$WORKSPACE/list.csv"
T --work "$WORK_ID" publish list list.csv --format csv/v1 --source source@1
T --work "$WORK_ID" evidence '副本与原件逐字节一致' --basis 'cmp 核对一致' --ref list@1
T --work "$WORK_ID" status --brief --deliver list@1
T --work "$WORK_ID" deliver --request-id release-1 --ref list@1
T --work "$WORK_ID" finish --delivery release-1
```

先确认 `content_ready` 为真。需要交付目录时，签收前的 `ready` 为假。`deliver` 原样复制，重新计算摘要并签收，落盘后由 `finish` 复查目录和内容。只需登记版本时，激活时省略交付目录，最后用 `finish --deliver list@1`。批量登记、多个文件和相对路径布局见[命令示例](results.md)。

## 接班和阶段交接

- `--work ID context` 返回当前职责、输入、动作和角色指南。`context --brief` 返回简版快照。`blocked` 提供受阻原因，完整上下文的 `missing` 标出待填参数。`status` 看在途事项与验收缺口，`artifacts --ref 名称@版本` 点查归属和来源。需要完整声明、状态记录或文件路径时，在 `discover`、`status` 或 `artifacts` 后加 `--detail`。`team` 查绑定和交接。
- 接续已有工作时，主会话核对宿主实际会话和工具回执，用 `resume` 恢复。成员保留父会话给出的完整命令前缀，先执行 `context --wait-bound 15`。Trellis 的原生调用建议按适配器声明和项目限制生成。宿主按现场工具和实际授权执行。`execution=proposal` 的建议由宿主执行，实际回执另外绑定。
- 用 `transition --check` 预检阶段切换，通过后按返回的修订提交，进入新阶段再读取 `context`。用 `status --stage s1` 和 `team --stage s1` 回查原阶段。架构扩展命令以原阶段的架构为准。[切换与接班命令](sessions.md)
- 纯查询成功退出 0。验收、切换、交付有缺口或等待绑定超时退出 1。参数、权限、版本或状态冲突退出 2。重试带上原请求 ID、相同参数和内容。

## 版本和扩展

本版使用宿主 API 4、架构 API 5、项目配置格式 2 和工作项格式 5。旧格式工作项读取时报告实际和所需版本，原文件保留。工作项用 `work_id` 标识，由 `--work ID` 选取。工作项目录 `.trellis/work/ID/` 下保存状态文件 `work.json` 和事务锁 `work.lock`。外部架构在 `architecture.json` 中声明 `"architecture_api": 5`，驱动通过 `trellis.core.architectures` 的只读 `Kernel` 接口查询协作事实。用 `discover --detail` 查看接口版本。[架构接口与示例](DESIGN.md#协作架构)

[开发守则](../AGENTS.md) · [设计与扩展接口](DESIGN.md) · [版本记录](PROGRESS.md)
