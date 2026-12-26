# Actrell 7

Actrell 让大模型按一份架构原文开展工作。架构决定事实、操作和完成条件，宿主决定用几个 Agent 以及怎样分工。实例可以在新会话里接续。

## 安装

准备 Python 3.10+，从归档目录执行以下命令。以支持 ~/.agents/skills 的宿主为例。

~~~sh
mkdir -p ~/.agents/skills
tar -xzf actrell.tar.gz -C ~/.agents/skills
ln -s actrell/skills/actrell-multi-agent ~/.agents/skills/actrell-multi-agent
~/.agents/skills/actrell/run start
~~~

主 Skill 在适合并行或复核时按需读取协作 Skill。同级链接也允许单独点名 $actrell-multi-agent。升级时使用全新安装目录。可以直接用 python3 /安装路径/actrell/__main__.py 运行。

## 一段文字启动

~~~sh
mkdir -p ~/.actrell/architectures/editor
cat > ~/.actrell/architectures/editor/ARCHITECTURE.md <<'EOF'
根据读者需求修改稿件，保留原始事实，并说明重要改动。
EOF
~~~

在业务项目中向宿主提出委托。

> $actrell 使用 editor 把“12 月 2 日下午两点在活动中心有活动”改成面向社区成员的简明通知。附修改理由和实例编号。

原文可以直接运行，首次正式启动保存轻量定义。需要字段契约、组织或复杂规则时，宿主可以[编译、比较和选版](actrell/references/compilation.md)。在不同项目复用同一版，运行实例各自独立。

## 运行接口

| 命令 | 用途 |
| --- | --- |
| start NAME | 查看原文和输入模板，加输入 JSON 创建实例 |
| read ID | 接续实例，按 ref 查询局部信息或按 since 查看变化 |
| act ID 操作名 JSON | 填写当前 actions 中的模板，执行架构允许的操作 |

主 Agent 核实后用 finish 确认交付。架构检查完成条件，正式回执 completed=true 时实例封存。预演用 --check。相同请求编号可重放。外部文档由宿主保存、版本化并核对，实例可持有项目相对路径。

[通用 Skill](actrell/SKILL.md) · [多 Agent Skill](actrell/skills/actrell-multi-agent/SKILL.md) · [CLI](actrell/references/cli.md) · [Python 和 MCP](actrell/references/tools.md) · [恢复](actrell/references/recovery.md)

## 架构作者

| 随包架构 | 展示的能力 |
| --- | --- |
| [文献双图黑板](actrell/architectures/literature-board/ARCHITECTURE.md) | 架构自行使用 SQLite 管理文献、观点、跨图证据、共享疑问和修订，按局部关系或增量读取 |
| [定额投票](actrell/architectures/quorum-vote/ARCHITECTURE.md) | 轻量状态、自定义投票动作和确定性计票检查 |
| [调研组织](actrell/architectures/research-brief/ARCHITECTURE.md) | 按需启用团队能力，使用角色、工作、版本引用、覆盖和复核 |

例如，向宿主提出以下委托。

> $actrell 使用 literature-board 研究博物馆展期。简章记载展至 3 月 10 日，后发公告引用简章并将展期延至 3 月 17 日。记录两份材料及其关系，比较两种观点，核实哪个日期适用，提交判断和实例号。

[架构包](actrell/references/authoring.md)可以提供 initialize、observe、act、evaluate。架构根据事实决定提供什么操作，宿主可自由选择合法方向。内核负责实例隔离、版本、请求幂等、并发和封存。通用记录默认开放。需要专有业务规则时可关闭通用记录。可选 [team](actrell/references/team.md) 模块管理工作、角色、审批、业务分区和依赖。

## 存储和版本

- ACTRELL_HOME 默认为 ~/.actrell。个人库在 architectures/。config.json 可配置其他库，例如 {"libraries":{"company":"/path/to/library"}}。同名时用 company/名称。
- 项目 .actrell/config.json 支持 {"storage":{"backend":"auto","path":".actrell/v7/instances","timeout_ms":5000}}。auto 沿用已有后端，新路径在支持锁与原子替换的 POSIX 环境优先用 file。也可指定 sqlite。
- 架构自有数据位于项目 .actrell/v7/data/实例号/。试跑使用独立的用户目录。架构可自行创建数据库，和内核后端自由组合。迁移时一并备份实例及其数据目录。
- Python 代码在宿主进程运行。外部架构按名称和内容版本授权。修改原文、代码或资料后重新授权。已启动实例使用原快照。7.0 使用独立存储路径和新定义，旧项目使用 6.6 接续。

## 开发与发布

~~~sh
python3 -B -m tools.render_references
python3 -B -m unittest
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
~~~

[版本说明](docs/CHANGELOG.md) · [架构开发](actrell/references/authoring.md) · [字段规格](actrell/references/contracts.md)
