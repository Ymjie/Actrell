# Actrell 6.1

基线 a79b7e9。审计发现运行核心预设最终工作、阻止交付时返工、复核和采纳混合、数组输入强制声明覆盖、提取说明重复。按操作契约与可选规则分层。

阶段 1 · 拆分通用规则。验证未启用的覆盖和引用要求可以省略，23 项通过。

阶段 2 · File / SQLite 存储独立分区，正式变更支持权限、版本、预演和独立审批。审批重新核对版本，冲突时整笔回滚。25 项通过。

阶段 3 · 角色可授权修订、暂停、恢复和撤销。按全局及类型检查资源，工作标准在首次领取时冻结。27 项通过。

阶段 4 · 事项状态独立于工作。覆盖跨对象循环、取消后保留缺口、正式判断、独立审核和撤销授权。29 项通过。

阶段 5 · 开放启动、固定与多成果交付、交付中追加、封存前处置可选工作。复核与替换使用确切成果版本，级联检查引用。32 项通过。

阶段 6 · 通过操作引用发现契约与模板。定义使用只追加的修订，预演不登记，旧实例按快照接续。34 项通过。

阶段 7 · 精简 Skill，参数说明归内核，更新四份手册与维护入口。三份架构夹具只含自然语言。随包 7 页链接和代码检查、34 项测试通过。

阶段 8 · 首轮 DeepSeek 实测完成三份架构和跨会话接续。启动定义与实参混淆、提议字段层级猜测、操作发现与执行范围不一致，已修正模板、查询方式及结构化错误。新增业务分区绑定、判断引用失效及审批重验回归，38 项通过。

## 独立安装和实测方法

仓库基线 `a79b7e9`。按顺序提交能力边界 `d6cbaba`、正式分区 `bc17bc2`、动态组织 `023b183`、事项与依赖 `07bfac1`、交付 `c411ed9`、协议 `a7e157d` 和随包资料 `96a195e`。首次真实交互后修订至 `eff6f94`。

从仓库根运行 `python3.12 -B -m tools.render_references`，核对两份架构、七份 Markdown 和可运行示例。运行 `python3.12 -B -m unittest`。在 Python 3.10.22、3.11.15、3.12.13、3.13.14、3.14.6、3.15.0rc2 首轮各执行 38 项，最终各执行 39 项，共 234 次通过。3.10 使用 uv 离线环境，3.15 为候选版。

`git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/` 只包含 actrell 目录。逐一对比 36 个文件与 Git 工作树。每个新项目将归档解到 `.agents/skills`，项目根 `.actrell/config.json` 指定后端，架构直接复制到 `actrell_architectures/名称/ARCHITECTURE.md`。运行定义保存在项目的 `.actrell/definitions`，正式实例由 `.actrell/instances` 管理。临时验收工作区为 `/tmp/actrell61.VVH6sOAx`。以下为可追溯的实测记录，未将临时实例、原始会话或领取凭据打入发布包。

Codex CLI 0.172.0 从各项目根启动，每次启动独立会话。

```sh
codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write -m wb2api/deepseek-v4.1-flash --json '任务说明'
```

任务说明指定业务情景和要观察的行为。宿主只读 `.agents/skills/actrell/SKILL.md`，经同目录 run 读取架构原文和命令回执。核对 CLI 的 command_execution 记录。启动一般依次执行 architectures、architectures NAME、按需 --ref extraction、activate NAME 输入 --version 版本 --definition 定义。通过 advance 读取下一步，context --ref contracts/propose/意图 查询提议模板，propose、advance、claim、submit 循环。交付以正式 advance 为准。验收者另起进程重开实例，读取各交付引用，重复 advance 核对修订号并验证封存后写入被拒。

## 首轮真实宿主

- [创业公司](../../tests/fixtures/startup/ARCHITECTURE.md) · File，`i-39fc436ef3da4bf2bde766d8422f78c6`。从 CEO 增设社区雨伞探索部，两名探索员用“产品方向探索”标准同时比较押金制与免费信用制。H5 登记押金托管要求，基于 24 人与 36 人使用意愿及 60 元与 30 元成本，H6 转型、H7 撤销要求、H8 更新经营状态，H9 选择 R1、R2。修订 18 封存。
- [开放式创新组织](../../tests/fixtures/innovation/ARCHITECTURE.md) · SQLite，`i-bbfff2971050452ab1631800b6a56b21`。初始无角色和工作类型，新增夜读策划、成本审校、体验观察和噪音审计角色。自创嵌套方案字段，故意提交错误预算，收到 `核心安排.预算上限元: expected integer`，同一领取修正后得到 R1。静读与分享争议经桌面推演 R2 后判断满足。H8 提出交付，新增噪音调查使 H9 记为失效，H12 重选 R1、R2、R3，修订 25 封存。
- [自组织团队](../../tests/fixtures/team/ARCHITECTURE.md) · File，`i-fa199a8c43054827b437f5fab8b86441`。旧书交换按“活动策划案”同时领 W1、W2，资源从 2 降至 1，调整场地报名与统筹成员分工。修订 17 留下 R1 和执行中的 W2，记忆 `m-87c90d5abf034997832a97fd1b167f30`。第二个会话只获两个标识与接续指令，通过 context --memory 恢复，临时放宽至 2，W3 依赖 W1 并引用 R1。R2 形成后恢复至 1，W2 以原领取完成 R3。业务状态 v3，修订 27 交付三份成果。

首轮创业公司曾误查 `--ref details`，并在填业务分区时反复尝试外层 intent、type 等。创新组织一度将定义作为输入，修正后的输入仍带多余的 basis 和 rules。多次出现把 reason 放到变更外或给普通工作加 work 包裹。更新通用发现、原文提取说明、字段归属、版本提示与错误回执，再用相同架构原文换业务情景复测。

## 独立 CLI 回归

- 基线 6.0 创建的执行中实例 File `i-1d0a6d3ae8c84893949dfccea41b342d` 与 SQLite `i-47f668dc77b74c15b03c42eea708576a`。6.1 通过 context --ref W1 取回原领取并提交，固定交付 R1，在修订 6 封存。最终归档再次重开并核对。
- 归档内 research-brief，使用回归用提取定义和十个样品架清点问题。File `i-19dc64efc4e742fc82fa2fa58ea2d627` 与 SQLite `i-d8852a33c920497fbd607922b8561598`。每个 CLI 调用独立进程。实际领取 5 → 3 → 2，提交 3 → 5 → 2，另加抽查和独立复核，制作者无法领取复核，交付引用前十一份成果。预演仅预测，正式推进在修订 37 交付 R13。

## 复测与第二轮调整

- startup-final · SQLite，`i-0cfa50b5ef914e4da0423836987387b9`。只预置 CEO，新增上门服务部和自取服务部。H5 登记“方式盈利比较”，H6 设置类型上限 2。同时领取两份工作，生成单均利润 −3 元与 2 元，H9 转向自取、H10 引用两份成果撤销上门要求，H11 更新业务状态，H12 直接选择 R1、R2。修订 21，正式完成。该轮启动和提议均无参数拒绝。
- innovation-final · SQLite，`i-081cca1d385e40bb95fe403cf445a0fe`。模型提前设了两个角色和三种工作类型，再增设雨天调查员。复核者拒绝花费 200 元的初稿并通过零预算修正版。误抄领取标识、引用未采纳的 R1 均被拒。W5 将要解决的事项当作前置，关联时报循环，取消并重建 W6。H5 选择 R3、R5，追加雨天要求使 H6 失效。调查、独立复核和推演后 H10 满足第二个事项，H11 交付 R5 至 R9，修订 47 封存。
- vote-final · SQLite，`i-fd65d17cd2eb442b8ddc4056bff5b99e`。按内置投票原文提取，两票门槛、三人名单。甲改票覆盖 R1，乙投下午，丙弃权。错误的上午 1 下午 1 被 tally 约束拒绝，按原领取修正为上午 0 下午 2，修订 18 交付 R4。
- 复测暴露一个新的猜参点。没有声明判断字段的事项，宿主在 judgment 中试填 satisfied、decision、status、approved、met 后才省略。已按每个事项的实际契约生成满足模板，拒绝时精确定位 judgment 并提示如何改正。同时补充等待和关联的方向、成员绑定、自动绑定角色、领取状态和错误修正说明。回归增加直接填写模板的用例，共 39 项通过。

## 最终宿主验收

五个独立任务从 `eff6f94` 归档开始，提取指导、判断模板调整在 `14b151a`。以下记录标明跨归档接续。各项目只提供任务和业务原文，所有场景使用同一份通用 Skill。

- team-final · File，`i-3b51c6aa22d148c1bbaf8531e805c75d`。12 人周末步行团增设路线、安全、补给组，用“步行团方案单元”并行领两份工作。拒绝过无效 JSON、普通工作多填 by、与类型冲突的角色，按回执修正。H7 登记组织状态，H8 确定交接，R1 完成后修订两个组的成员与职责，H12 并发降为 1，H13 更新业务状态。释放 W2，在修订 20 记录 `m-17faae855dc34675b0b8930e7e61af5d`。更换归档后，新会话通过两个标识重开，沈禾重领 W2，读取 R1 并在保障方案正文中落实路线、撤离和补给。该轮使用正文引用，W2 的 depends_on 和 materials 为空。首轮旧书交换另有 W3 显式依赖。H14 由林岚选择两份成果，修订 25 封存。
- innovation-check · File，`i-f1304938226245479699768628156568`。使用修订后的模板，从零角色、零工作类型、开放交付开始，依次登记主持人、设计师、虚构实验记录员和临时评审员。H5、H6 形成两种标准，W1 设计旧纸箱防滴方案，W2 模拟吸水实验。H7 登记争议、H8 改派、H9 依据 R2 满足，判断提交一次通过。H10 撤销临时角色，H11 选择 R1、R2，修订 21 封存。宿主最后用 results/R1 和 results/R2 取回详情时遇到拒绝，改查 results 成功。统一分区读取逻辑后用原查询复验。

### 仅一段原文

两个空项目只有下列原文，文件为 `actrell_architectures/paragraph/ARCHITECTURE.md`。

> 成立一个由负责人自主组织的团队。根据用户目标决定需要哪些人、开展哪些工作、建立什么制度。允许根据实际情况调整方向。所有重要问题得到解决后，由负责人判断并交付最合适的成果。

- paragraph-final · File，`i-cd44ea060af343f4aca65c11a320444f`。纸笔签到交接。首次把成员姓名写成输入绑定，修正后提取时提前规划两种角色和六种工作。遇雨转移室内，角色类型限制阻止新增工作，宿主新增变更执行者及“变更确认”标准，取消两份重复工作。完成 9 份，修订 42 交付 R9。
- paragraph-check · SQLite，`i-f7e755a0b3794bb3981249bc08b9f524`。改进提取提示后同一段原文得到空 roles、空 kinds、开放交付。宿主用空输入启动，把具体现场情况写入运行中的决策和工作。H1 至 H3 动态增设负责人和两名志愿者。H4 确立右门关闭、左门导流。W1 和 W2 分别提交纸牌、站位、口令和控流规则。W3 明确依赖 W1、W2，负责人汇合为执行指令。曾误抄实例 ID，修正后提交成功。H5 选择全部三项，修订 17 时已提出交付且仍可操作。随后正式 advance 在修订 18 封存。

### 完成回执摘录

每行均为正式 advance 的核心字段。另起进程重放 advance，修订号稳定，逐项展开交付引用并确认封存后 memory 写入被拒。

```json
[
  {"instance_id":"i-0cfa50b5ef914e4da0423836987387b9","revision":21,"completed":true,"sealed":true,"gaps":[],"deliverables":["R1","R2"]},
  {"instance_id":"i-081cca1d385e40bb95fe403cf445a0fe","revision":47,"completed":true,"sealed":true,"gaps":[],"deliverables":["R5","R6","R7","R8","R9"]},
  {"instance_id":"i-3b51c6aa22d148c1bbaf8531e805c75d","revision":25,"completed":true,"sealed":true,"gaps":[],"deliverables":["R1","R2"]},
  {"instance_id":"i-fd65d17cd2eb442b8ddc4056bff5b99e","revision":18,"completed":true,"sealed":true,"gaps":[],"deliverables":["R4"]},
  {"instance_id":"i-f1304938226245479699768628156568","revision":21,"completed":true,"sealed":true,"gaps":[],"deliverables":["R1","R2"]},
  {"instance_id":"i-f7e755a0b3794bb3981249bc08b9f524","revision":18,"completed":true,"sealed":true,"gaps":[],"deliverables":["R1","R2","R3"]}
]
```
