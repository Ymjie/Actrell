# Actrell 7

宿主选择工作架构，模型根据委托、当前事实和可用操作推进。启动、接续与写入共用同一套 JSON 填写规则，实例可以跨会话恢复。

## 安装

准备 Python 3.10+，从归档目录执行以下命令。以支持 ~/.agents/skills 的宿主为例。

~~~sh
mkdir -p ~/.agents/skills
tar -xzf actrell.tar.gz -C ~/.agents/skills
ln -s actrell/skills/actrell-multi-agent ~/.agents/skills/actrell-multi-agent
~/.agents/skills/actrell/run start --json '{}'
~~~

主 Skill 在适合并行或复核时按需读取协作 Skill。同级链接也允许单独点名 $actrell-multi-agent。升级时使用全新安装目录。可以直接用 python3 /安装路径/actrell/__main__.py 运行。

## 使用

直接向宿主提出委托，例如“$actrell 根据这两版运行报告核实升级后的资源消耗”。空项目使用唯一随包的[通用黑板双图](actrell/architectures/blackboard/ARCHITECTURE.md)。Planner 自动登记委托，依据双图变化提出探索任务，遇到判断间的质疑时登记复核问题。模型可以先提出假设、连续收集材料、按发现拆分任务或回到已有分支。正式交付要求黑板问题全部核实，结论有可追溯的多跳依据。

宿主也可在项目 .actrell/config.json 中设置 {"architecture":"user/editor"}。例如将以下原文存入 ~/.actrell/architectures/editor/ARCHITECTURE.md。

> 根据读者需求修改稿件，保留原始事实，并说明重要改动。

首次正式启动自动保存轻量定义。需要结构化字段、组织或复杂规则时，宿主可以[编译、比较和选版](actrell/references/compilation.md)。切换项目绑定只影响新实例。

## 运行接口

| 工具 | CLI 同形调用 | 用途 |
| --- | --- | --- |
| actrell_start | RUN start --json '{}' | 获取启动表单，补齐 inputs 后创建实例 |
| actrell_read | RUN read --json '{"instance_id":"ID"}' | 接续，按 ref 查局部，按 since 查增量 |
| actrell_act | RUN act --json '{"instance_id":"ID","action":"操作名","values":{}}' | 复制 actions 下的固定值，按同名 fill 填写 |

RUN 指安装目录的 run。预演在参数中加 "check":true。主 Agent 核实后用 finish 确认交付。正式回执 completed=true 时实例封存。带 request_id 的相同操作可重放。长材料由宿主保存并核对版本，实例可持有项目相对路径。

[通用 Skill](actrell/SKILL.md) · [多 Agent Skill](actrell/skills/actrell-multi-agent/SKILL.md) · [CLI](actrell/references/cli.md) · [Python 和 MCP](actrell/references/tools.md) · [恢复](actrell/references/recovery.md)

## 架构作者

用 RUN architectures 列出架构，RUN start NAME 查原文、表单和授权状态。兼容位置参数调用。内置黑板由架构自行管理 SQLite，测试用的投票与调研包位于 tests/fixtures/。

[架构包](actrell/references/authoring.md)可以提供 initialize、observe、act、evaluate。架构根据事实决定提供什么操作，宿主可自由选择合法方向。内核负责实例隔离、版本、请求幂等、并发和封存。通用记录默认开放。需要专有业务规则时可关闭通用记录。可选 [team](actrell/references/team.md) 模块管理工作、角色、审批、业务分区和依赖。

## 存储和版本

- ACTRELL_HOME 默认为 ~/.actrell。个人库在 architectures/。config.json 可配置其他库，例如 {"libraries":{"company":"/path/to/library"}}。同名时用 company/名称。
- 项目 .actrell/config.json 支持 {"storage":{"backend":"auto","path":".actrell/v7/instances","timeout_ms":5000}}。auto 沿用已有后端，新路径在支持锁与原子替换的 POSIX 环境优先用 file。也可指定 sqlite。
- 架构自有数据位于项目 .actrell/v7/data/实例号/。试跑使用独立的用户目录。架构可自行创建数据库，和内核后端自由组合。迁移时一并备份实例及其数据目录。
- Python 代码在宿主进程运行。外部架构按名称和内容版本授权。修改原文、代码或资料后重新授权。已启动实例使用原快照。恢复旧版随包实例时一并保留 ACTRELL_HOME 中的版本授权。7.0 使用独立存储路径和新定义，旧项目使用 6.6 接续。

## 开发与发布

~~~sh
python3 -B -m tools.render_references
python3 -B -m unittest
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
~~~

[版本说明](docs/CHANGELOG.md) · [架构开发](actrell/references/authoring.md) · [字段规格](actrell/references/contracts.md)
