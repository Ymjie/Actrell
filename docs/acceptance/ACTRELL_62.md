# Actrell 6.2 实施与验收

基线 3a0bec0。模型说明分布于定义、校验、摘要、领取、CLI，幂等回执还会保存已渲染模板。先用 a79b7e9 和 3a0bec0 分别在 File 与 SQLite 创建领取中的实例，留待新版重放。

阶段 1 · 将可用性、操作契约和决策事实抽到 kernel/facts，错误附带标识、字段、引用和参数。39 项测试通过。

阶段 2 · 引入五份交互资料和稳定标识，验证重复、缺失、占位符、断链及独立版本。资料工具验证 12 页，专用测试通过。

阶段 3 · 提取与表单改由交互层渲染，移除内核 protocol 和内核模板逻辑。40 项测试及 12 页资料检查通过。

阶段 4 · 系统生成的复核目标、失效与状态原因用结构化事件保存。宿主回执按代码生成说明和修正模板，Python 保留公共异常并提供 feedback。40 项通过。用户确认 6.2 直接使用新格式，取消旧版兼容。

阶段 5 · File 62 与 SQLite AC62 只读写新格式。四个实际旧版样本返回 storage.version。新实例重放原领取和先前未完成的 advance 时复用原事实，改版提示立即生效。模拟渲染异常和资料缺失后提交仍可重开。42 项通过。

阶段 6 · 补齐交互维护手册、冻结输入回归、内核依赖边界和 CLI/Python 回执等价检查。资料工具验证 13 页，46 项测试通过。

阶段 7 · 初测归档 5d8ef45。b43d28b 只改 interaction 目录，按相同任务复测提取与表单。投票首轮另发现改票依赖首次投票时新成果被级联移除。文稿修订复现失败后修复通用替换规则，47 项通过。

复测发现带请求编号的首次提交在计算签名时提前校验，丢失修正模板。现对已有回执优先重放，新请求验证通过后计算签名。提议层级错误复用可用操作契约，过期领取仅引导查询。补充排队、业务材料、记忆和候选版本指引。48 项测试通过。

## 独立安装和宿主实测

从仓库根执行 `git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/`。每个项目在独立空目录解压至 `.agents/skills/actrell`，配置 `.actrell/config.json` 的 storage.backend。项目架构只复制下表所指原文到 `actrell_architectures/名称/ARCHITECTURE.md`。所有业务材料为模拟数据，验收观察宿主操作、契约与正式状态。读书会的房间、出席和纸飞机试飞记录均属模型模拟。

宿主命令为 `codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write -m wb2api/deepseek-v4.1-flash --json '任务'`。限制宿主只读随包 SKILL.md，使用同目录 run 读取架构原文和 CLI 回执。核对每个会话的 command_execution，实际只读了 Skill 和执行 run。实例和定义位于各项目的 `.actrell/instances` 与 `.actrell/definitions/6.2`。本机临时目录 `/tmp/actrell62.IHfRQtD0`，原始日志保留在包外。以下记录可独立核对测试条件及结果。

| 项目及原文 | 任务和调用结果 |
|---|---|
| [startup](../../tests/fixtures/startup/ARCHITECTURE.md) | 付费旧书代取。初测未将 CEO 登记为角色，且 direction 输入未声明。复测初始只有 CEO。H1 登记经营事实，H2 决定并行，H3 建立路线经济性比较标准，H4、H5 成立两组。员工甲乙分领 W1、W2，骑行 5−2=3，打车 6−9=−3。H6 登记亏损事项，H7 转向骑行，H8 据成果撤销，H9 交付两份结果。 |
| [innovation](../../tests/fixtures/innovation/ARCHITECTURE.md) | 零成本换书角。复测从零角色、零类型开始，增设策划、运营评估、学生志愿和防护调查四个角色。动态嵌套契约故意把数字写成字符串，初测 resources[0].cost、复测 fictional_budget_yuan 均在下一次提交修正。桌面推演引用 R1，H5、H6 登记和满足高峰秩序事项。H7 先交付 R1、R2，W3 追加防潮调查，R3 触发 H8 失效，H9 三份成果重交。 |
| [team](../../tests/fixtures/team/ARCHITECTURE.md) | 8 人纸飞机活动。成立统筹、执行、质检、交接四组，复用纸飞机任务单。并行领取后 H8 将上限从 2 调到 1，H9–H12 修订角色。交接时修订 22，已完成 R1 并释放 W2。下一会话只凭实例和记忆 `m-d3f959fac584418a80beec6d441d6fa7` 接续，重新领取、提交 R2，质检乙独立复核 R2，四项要求满足。记忆升至第 2 版，封存后的再次更新遭拒。 |
| paragraph | 4 人午间读书会，两位志愿者，场地临时关闭。复测按原文动态设负责人、场地志愿者、内容志愿者和联络员，解决场地、参加确认与方案就绪三项要求，交付四份成果。 |
| [research](../../tests/fixtures/research-brief/ARCHITECTURE.md) | 第一次会话在启动后结束。新会话凭实例与任务接续。台账 A 已报 19，记录 B 限 20。两位调研员作答，核验员乙独立复核第二题，撰稿人丙的 R4 引用 R1、R2、R3，结论为余 1 席。 |
| [vote](../../tests/fixtures/quorum-vote/ARCHITECTURE.md) | 甲从 12 点改投 13 点，乙投 13 点，丙弃权，最低 2 人。初测 i-3217f402670c4780b426241d08db8d3f 碰到替换缺陷，停在修订 12，宿主新建实例完成。修复后的两次定向复测均确认 W2 依赖 W1，当前票为甲 R2 和乙 R3。末轮错误票数 1/1 被拒，使用相同请求编号 close-w4-tally-20261226 重交 0/2，R4 正式封票。 |

paragraph 的完整原文如下。

> 成立一个由负责人自主组织的团队。根据用户目标决定需要哪些人、开展哪些工作、建立什么制度。允许根据实际情况调整方向。所有重要问题得到解决后，由负责人判断并交付最合适的成果。

### 实际调用统计

首提取指第一次 activate（含预演）的返回。查询计入 architectures、context、config、instances 与帮助。参数列统计 parameters 类拒绝和 CLI 解析失败，含刻意错填。重复按同会话同命令、错误码和字段再次失败计。恢复距离按拒绝出现顺序，统计到下一次同命令成功经过的 CLI 调用次数，含中间查询和成功调用。× 表示未再成功。查询距离只反映下一次同类查询，例如创新复测中查询 operations 被拒后继续执行，直到第 34 次调用才再次查询 context。均长是所有 CLI 输出去首尾空白后的平均字符数，包含帮助和拒绝。

| 会话 | 首提取 | 调用 | 参数 | 全部拒绝 | 重复 | 恢复距离 | 查询 | 均长 |
|---|---|---:|---:|---:|---:|---|---:|---:|
| v62startup | 拒绝 | 48 | 1 | 1 | 0 | 1 | 17 | 1684 |
| v62innovation | 通过 | 40 | 3 | 3 | 0 | 1,1,1 | 13 | 1878 |
| v62team | 通过 | 44 | 1 | 1 | 0 | 1 | 13 | 1487 |
| v62teamResume | 接续 | 58 | 1 | 3 | 0 | 1,2,× | 34 | 1482 |
| v62paragraph | 通过 | 45 | 1 | 1 | 0 | 1 | 14 | 1624 |
| v62research | 通过 | 5 | 0 | 0 | 0 | — | 3 | 3725 |
| v62researchResume | 接续 | 24 | 0 | 1 | 0 | 2 | 5 | 1969 |
| v62vote | 通过 | 70 | 4 | 9 | 1 | 1,1,1,2,9,3,8,2,1 | 18 | 1244 |
| v62startup-after | 通过 | 43 | 1 | 2 | 0 | 1,1 | 13 | 1698 |
| v62innovation-after | 通过 | 47 | 4 | 4 | 0 | 34,1,1,1 | 15 | 1823 |
| v62paragraph-after | 通过 | 47 | 0 | 1 | 0 | 2 | 13 | 1616 |
| v62vote-after | 拒绝 | 29 | 0 | 3 | 0 | 1,2,1 | 6 | 1521 |
| voteCheck | 拒绝 | 36 | 2 | 8 | 3 | 7,6,5,3,1,1,2,1 | 11 | 1244 |
| voteFinal | 仅发现 | 2 | 0 | 0 | 0 | — | 2 | 2240 |
| voteFinish | 拒绝 | 31 | 1 | 6 | 0 | 4,3,2,1,2,1 | 5 | 1433 |

### 交互层单独优化

初测 `5d8ef45` 使用交互版本 `60d3c4fa6abf2b89`。`b43d28b` 仅改动 actrell/interaction 下六个文件，交互版本 `bee7b507bac6e35e`。四个 -after 项目用相同原文、任务和后端从空目录重新执行。原先 startup、innovation、paragraph 将具体任务写入 goal，前两者 inputs 为空。复测三者均把委托放入 objective，定义改为通用组织目标。投票初测误用 activate --request-id、intent、const，复测消失，但首次提取缺少输入，下一次修正。样本只反映本轮，个别场景误填和查询增加。

复测还出现过把业务名称填入 materials、用 --ref operations、额外包裹 work、错填 obligation.judgment.satisfied。复测中 work 层级和 judgment 字段均在下一次提议中纠正。`5629cc7` 修复成果替换后 voteCheck 专门验证依赖。`a8dc3f2` 的交互版本为 `e7e099a8c2786221`，voteFinal 在发现后结束，voteFinish 在同项目重新启动。末轮先误用 pattern，再纠正输入、角色与计票表字段，仍有一次跳过 advance 提前领取，按拒绝提示推进后成功。

### 完成回执与重开

使用最终代码归档的启动器在各独立目录执行 instances、context、advance 和 context --ref R编号。下表各实例重开后均为 sealed=true，advance 返回 completed=true、advanced=false、gaps=[]，修订号不变，逐项读回交付成果。另行尝试写记忆均被拒绝，团队记忆仅在指定编号时读回。

| 项目 | 后端 | 实例 | 修订 | deliverables |
|---|---|---|---:|---|
| startup | File | i-f95ab5bf77ea491b8619a530d9839bc4 | 19 | R1,R2 |
| startup-after | File | i-11f3a8f229cd400fa48de4b2652b82d3 | 19 | R1,R2 |
| innovation | SQLite | i-bce792bd26c348579e7976213d44de95 | 22 | R1,R2,R3 |
| innovation-after | SQLite | i-0724c039815b4cacacab2fd784c90d76 | 22 | R1,R2,R3 |
| team | File | i-e0d0a2dae6604db1b197929447f6e47d | 39 | R1,R2,R3 |
| paragraph | SQLite | i-1b7bc435fa9b4430b1907bfe29bcfdd9 | 25 | R1,R2,R3,R4 |
| paragraph-after | SQLite | i-1cd8130f5885494fb1b3e9f84473bfb3 | 30 | R1,R2,R3,R4 |
| research | File | i-6003a76e8192445a857fd91ecb28980e | 17 | R4 |
| vote | SQLite | i-85ee1a42233442318f7dcd01775e869d | 23 | R5 |
| vote-after | SQLite | i-d67f0c3f5e754503bf9058eafadc7ccd | 17 | R4 |
| vote-check | SQLite | i-82140369f5b744e29b029a7ec631f7ce | 17 | R4 |
| verify-vote | SQLite | i-1e56d91e9bb94d4e9e101e7544edd46d | 17 | R4 |

### 独立 CLI 脚本与版本回归

- 双后端分别从空项目安装，十个问题分批领取 5 → 3 → 2，单独抽查并拒绝本人复核，第二人通过后形成 R13。预演只报告 would_complete，正式推进封存。File 实例 `i-4de4dd517ade4054939e8db1217747f7` 和 SQLite 实例 `i-b41d04e58f434c10b2b17019aff94855` 均为修订 37。
- 最终归档再运行一行纯 Markdown“自行安排清点并交付。”，验证工作误包裹、带请求编号的错误类型和修正模板、记忆版本冲突、预演、封存及原提交重放。File `i-d46791f3e6924a32be8ceb0b81fd4e35` 与 SQLite `i-99d726c1187948008d6a583640f3cb51` 均为修订 7、交付 R1。四个实例通过相同的重开与封存检查。
- 从仓库根运行 `python3.12 -B -m tools.render_references` 检查 13 份 Markdown、示例、链接、交互资料和内置架构。`python3.12 -B -m unittest` 通过 48 项。3.10.22、3.11.15、3.12.13、3.13.14、3.14.6、3.15.0rc2 各运行完整 48 项，全部通过。安装包逐文件比对 Git 跟踪的 actrell/，共 50 个文件。
