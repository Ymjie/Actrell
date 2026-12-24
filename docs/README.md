# Trellis 使用指南

Trellis 用工作项保存目标和进度。主会话创建工作项，后续会话凭 `work_id` 接续。每个阶段使用自己的命令和角色说明。

## 快速开始

需要 Python 3.12 和 POSIX 文件系统。假设项目根目录下已有 `trellis/` 包。以下以 Codex 入口为例，`T` 是主会话命令的简写，`W` 用于操作指定工作项。

```sh
T() {
  trellis/hosts/codex/scripts/trellis --project "$PWD" "$@"
}
W() {
  T --work "$WORK_ID" "$@"
}
T discover
```

按用户指定的架构使用 `--architecture 名称 --by user`。省略架构时，Trellis 优先使用满足条件的项目默认值，其次选择唯一可用项。用户有额外要求时，用 `--constraint` 传递限制，`--require` 指定跨阶段特性，`--stage-require` 指定本阶段特性。需要自行选择时用 `T discover --detail` 查看分工和宿主限制。以下以单会话为例。

```sh
T activate --architecture solo --outcome '核对两份清单'
```

从返回值取 `work_id` 设为 `WORK_ID`。创建时已返回当前任务，接续时用 `W context` 取得同样的信息。`W --help` 列出当前阶段的命令，`W 动作 --help` 显示参数。实际可用动作取决于当前身份、授权和工作进度。

## Agent 从哪里得到指引

- Codex 只发现一个项目入口。主会话首次使用时按入口说明读取通用 Skill。成员收到完整任务或专用接单命令后，沿用自己的入口。[Codex 适配](../hosts/codex/SKILL.md) · [通用用法](../SKILL.md)
- 当前架构提供角色说明和动态指引。`context --brief` 适合刷新动作。命令示例供人查阅，执行时的任务说明由运行时生成。[指引与权限](reference/architecture.md#角色与指引)

## 按需查阅

| 场景 | 参考 |
| --- | --- |
| 选择或编写架构、切换阶段 | [内置架构](reference/architecture.md) |
| 两种团队架构的委派、接单、交接、复核与接班 | [团队协作](reference/cli.md#委派与接单) |
| `shared-work` 的工作板、共享事实和多级委派 | [共享实施](../architectures/shared_work/protocol.md) · [命令示例](reference/cli.md#工作板与事实) |
| 内置架构的版本、依据与文件签收 | [成果与签收](reference/cli.md#文件版本与签收) |
| 项目配置、Python 请求、事务与恢复 | [运行时接口](reference/runtime.md) |
| 安装 Codex Skill、启用 Hooks | [Codex 项目接入](reference/runtime.md#codex-项目接入) |

[开发守则](../AGENTS.md) · [版本记录](CHANGELOG.md)
