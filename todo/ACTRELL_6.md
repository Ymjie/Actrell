# Actrell 6.0 实施记录

基线 `c3bbb18`。第一阶段完成两份独立架构原文与投票约束，检查 Markdown 目录、约束导入及计票拒绝。

第二阶段完成目录发现、提取契约、原文依据检查、并发登记与版本化约束包。test_catalog 和 test_contracts 共 4 项通过。

第三阶段实现动态角色与版本、工作契约冻结、精确引用、独立复核和验收。test_flow、test_catalog、test_contracts 共 5 项通过。

第四阶段接通八个接口、九个回调与双存储事务。12 项针对性测试通过，覆盖进程中断、并发、快照、回放、预演、封存和 Memory 隔离。

第五阶段移除旧插件、动作、组合及专用支持代码，重写随包手册与示例。核对 7 份 Markdown、运行示例与 17 项回归，覆盖十题滚动领取 5 → 3 → 2、开放探索与渐进增强。

独立项目首轮 DeepSeek 实测完成。调研提取时遇到 kinds.brief.materials 和保留类型 review 的拒绝，宿主按回执修正。接续时原提取把撰稿人限制为只能引用 research，R2 引用被拒。已在通用提取契约、Skill 和原文明确权限位置、默认范围和保留类型。补测复核中发生替换的情况，结果创建即分配版本，采纳前重验材料与前一版本。19 项测试通过。

第二轮开放调研暴露出遗漏跨输入的逐项覆盖和正式引用类型的问题。按用户确认的职责边界，移除中间版本的 Markdown 固定声明语法。两份架构只描述业务，提取指导、候选定义核对、遗漏反馈与正式引用契约生成归通用 Skill 和内核。Python 约束使用投票业务字段名。

自然语言调研实测通过，八接口取回登记定义并复用于十题滚动验收。投票实测曾错误地将整个选项列表绑定给单张选票。内核现会在登记前核对绑定类型，并在创建实例前用实际输入检查字段约束。双路径拒绝测试确认错误定义没有写入缓存。

实测中宿主曾将定义与输入的位置互换，且给计票表选用了与计票程序不匹配的数组类型。内核现在提示参数位置，投票的定义校验提前检查选票文本和按候选项索引的计票表，拒绝后仍可重新登记。

## 第六阶段 · 独立安装与真实宿主

发布代码 `952c766`，基线 `c3bbb18`。仓库根执行以下命令。`tools.render_references` 核对两个架构、7 份 Markdown、包内链接与可运行示例。

```sh
python3.12 -B -m tools.render_references
python3.12 -B -m unittest
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
tar -tzf actrell.tar.gz
```

归档仅含 `actrell/`，30 个文件和 7 个目录。SHA-256 为 `6d2ef075d5f0774e1a26e5df67eb962a9517d40110efe531f7e982485da09451`。Python 3.10.22、3.11.15、3.12.13、3.13.14、3.14.6、3.15.0rc2 各运行 23 项测试全部通过。3.10 使用 uv 离线解释器。

每次将归档解压到新项目 `.agents/skills/`，用项目 `.actrell/config.json` 选择 file 或 sqlite。临时验收根目录 `/tmp/actrell6.79vKftjf`。在 `ship-file`、`ship-sqlite` 分别通过已安装的 `.agents/skills/actrell/run` 实测只有一段自然语言的轮值架构。首次登记后分别增加带包内相对导入的 Python 最低人数约束、修改下限、移去辅助源码。每个项目的三个历史实例均按各自快照重新打开，分别接受 1、2、3 人，后两版在低于各自下限时准确拒绝，修正后正式完成。

### 真实 Codex CLI

Codex CLI 0.172.0，每次独立会话。在空项目执行以下命令，提取和工作数据由宿主提交。

```sh
codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write -m wb2api/deepseek-v4.1-flash --json '任务说明'
```

首轮中间版本的调研在 `i-250ada612b1345d98deebaf997181f4f` 跨会话交付 R3。投票 `i-6e73e473376243b5b2edb3c057cd82de` 在 choice、tally 拒绝后各用原领取纠正，正式完成。另一次独立门槛测试 `i-1f1f9a75770247fa9a819e7330a10055` 在一人投票后尝试封票被拒，第二人投票后以 1 比 1 完成。中间测试有一轮宿主读取了 Skill 引用的开发手册，最终用新项目限定只读 SKILL.md、架构原文及命令回执。

### File · 开放调研及跨会话接续

项目 `final-file`。第一次会话只看 SKILL.md 和 `architectures research-brief` 回执，接收两份一致的客流记录。原文没有字段名。宿主自行命名“主题”“必答问题”“同时开展上限”，提取主控者、调研员、核验员、撰稿人四个角色，选择“调研回答”“简报正文”“简报”三个工作类型，声明逐题覆盖及最终引用。

1. 首次 `activate --check` 遗漏版本，按 field=version 提示补齐后预演与正式启动成功。实例 `i-831f49f8085e41ee91f469bcdf3182d5`。
2. 调用 `advance → propose → advance → claim → submit → advance`，以馆方周报和值班表生成 R1。连续两次 propose 增设增长分析师和增长计算工作，按回执提交带引用的 R2。宿主设计原始读数、指标核算、分步、汇总组成的嵌套数组和对象，计算周三 20 人到周四 25 人的增量 5 人及增幅 25%。
3. `memory ID --content …` 创建 `m-465380611d704fe78486c02706e68c5a` v1。第二次独立会话只提供 ID 与记忆标识，`context ID --memory M` 读取记忆，按原文、定义和 R1、R2 核对。曾给 advance 传不支持的选项，按帮助纠正。撰稿人和主控者分两轮交付 R3、R4。正式 advance 返回 completed=true、final=R4、revision=19、gaps=[]。R4 引用 R1 和 R2。封存后尝试更新记忆被拒，重开仍读到 v1。
4. 另用已安装的 CLI，复用同一份真实提取定义启动十道必答题，实例 `i-e3c348bc51ad4e4ba6ebba326196a447`。领取批次 5、3、2。第十题待核验时仍显示未覆盖，本人领取复核被拒，另一参与者核验通过。提交无效引用被定位到 `引用[0]`，纠正后预演 would_complete，再正式确认 R13、revision=37。上述两份实例使用 `6987e7d` 创建，最终归档独立重开，再次 advance 均保持原修订号和完成回执。

### SQLite · 绑定失败的修正

中间版本 `6987e7d` 测试中，宿主把 choices 数组绑定给 choice 字符串和 tally 字典。错误绑定进入缓存并造成工作无法填写，终止该临时测试。`866a628` 在首次登记前检查类型及实际输入，测试验证拒绝后缓存为空，使用新项目重新验收。

下一次预演发现宿主将 tally 提取成数组，但计票要求以候选项名称为键。终止该中间版本的测试。`952c766` 在投票定义登记前核对业务字段类型，错误声明可在同一项目修正重试。

### File · 自然语言项目架构

`verified-natural` 项目只有一份自行编写的 `actrell_architectures/lost-and-found/ARCHITECTURE.md`。原文要求值班员拟定招领启事，班长独立核验保留一项特征。DeepSeek 通过 SKILL.md 和 CLI 自行登记、提议并提交，值班员小禾的 R1 公开启事写明认领地点，保留“鲸鱼贴纸”供核验。班长小莫领取自动生成的 W2，展开 R1 后以 R2 确认通过。实例 `i-4c651c85b4064b529330e568015810da` 正式 advance 返回 final=R1、revision=9、completed=true。测试使用 `866a628`，最终归档重新打开后验收结果一致。

### 最终归档 · 两个新项目

两次均只读取通用 SKILL.md 和 run 的回执。项目中无仓库源码、测试夹具或预登记定义。命令流根据 Codex CLI 的 command_execution 记录整理，省略领取凭据。

- File 项目 `ship-natural` 只在 `actrell_architectures/shift-note/ARCHITECTURE.md` 写入“值班员根据交班记录整理一条提醒。写明待办、接手人和最晚处理时间，核对齐全即可交付。” 宿主执行 `architectures → architectures shift-note → activate --check → activate → advance → propose → advance → claim → submit → advance → context --ref R1`。自行提取工作“整理提醒”和三个字段。实例 `i-d4cf368a7db74bcb882f148bb22471fc` 的 R1 写入待办“清点前台备用钥匙”、接手人“小齐”、最晚处理时间“明天上午十点前”。正式完成，revision=6。
- SQLite 项目 `vote-pass` 使用内置 quorum-vote。`architectures quorum-vote` 后首次定义遗漏 rules，另一次在原文四项输入上增加了主持人，两次均按回执纠正。预演和正式 activate 通过，实例 `i-e1ce53470a6d4b42bb27322322a3a705`。四轮 `propose → advance → claim --by 姓名 → submit → advance` 完成。青禾提交“黄”在 choice 被拒后同一领取改为“蓝”形成 R1，改投“绿”形成 R2（version=2、replaces=R1）。晓雨投“绿”形成 R3。海星首次计票在 tally 被拒后原领取改为蓝 0、绿 2，形成 R4。正式 advance 确认 completed=true、revision=18、final=R4、gaps=[]。
- 两个项目再用独立 CLI 进程读取 context、results，重复正式 advance 核对完成状态与修订号。归档文件逐一与仓库 actrell/ 比对通过。

纯文字架构由宿主负责判断原文和提取结果是否语义一致。内核核对结构、原文依据、绑定、明确声明的覆盖与引用条件，执行已安装的 Python 业务校验。
