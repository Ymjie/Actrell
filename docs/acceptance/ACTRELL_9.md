# Actrell 9.0.0 独立安装与宿主验收

2026-12-27。基线 5c62884，发布包 2761f07。归档只含 actrell/ 的 53 个文件，run 可执行，解压后逐文件比对通过。SHA-256 为 6dbcf9cb0acbfdbe4ae3a254b13c7dad9aefeaf38810827d021733d00daa3f93。

## 环境与计量

~~~sh
git archive --format=tar.gz -o actrell.tar.gz 2761f07 actrell/
tar -xzf actrell.tar.gz -C "$INSTALL"
ACTRELL_HOME="$CASE/home" "$INSTALL/actrell/run" --project "$CASE/project" read --json '{}'
codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write --add-dir "$CASE/home" -m icompify/deepseek-v4.1-flash -c 'model_reasoning_effort="medium"' --json -
~~~

Codex CLI 0.172.0，DeepSeek 通过本机已配置的提供方调用。宿主进程也设置了隔离的 ACTRELL_HOME，工作目录为对应 project。各组独立，按题放入业务材料和存储选项。关闭插件、外部 MCP 和无关钩子。团队组开启原生委派，保留本机会话以复查子线程。无编号接续使用全新会话。原始记录留在本地，以下仅列必要事实和标识前缀。

以 tools/host_metrics.py 透传 RUN，计入查询、预演、失败和重试。回执字符为去除首尾空白的输出长度，包含错误。未缓存输入为 input_tokens 减 cached_input_tokens。阅读列为执行命令中读取 Skill 或公开手册的次数，同一命令读多个文件计一次。shell 包括运行入口及业务命令。外部复查独立计量。每个版本每题各取一次，选择路径和缓存会影响结果。

## 同题对照

| 任务 | 组别 | RUN | 拒绝 | 回执字符 | 未缓存输入 | shell | 阅读 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 尾款 · File | 普通 | 0 | 0 | 0 | 6794 | 2 | 0 |
| | 8.2 | 6 | 1 | 3346 | 10263 | 7 | 1 |
| | 9.0 | 4 | 0 | 1751 | 9808 | 7 | 2 |
| 邀请语 · SQLite | 普通 | 0 | 0 | 0 | 6577 | 3 | 0 |
| | 8.2 | 4 | 0 | 3213 | 11093 | 7 | 1 |
| | 9.0 | 4 | 0 | 1735 | 9443 | 7 | 1 |
| 装箱修复 · File | 普通 | 0 | 0 | 0 | 9749 | 6 | 0 |
| | 8.2 | 6 | 1 | 4118 | 14174 | 14 | 1 |
| | 9.0 | 4 | 0 | 1866 | 10866 | 10 | 2 |
| 工作坊首问 · SQLite | 普通 | 0 | 0 | 0 | 7063 | 2 | 0 |
| | 8.2 | 4 | 0 | 3790 | 12249 | 6 | 1 |
| | 9.0 | 18 | 0 | 15587 | 23771 | 17 | 3 |
| 工作坊无编号接续 | 普通 | 0 | 0 | 0 | 4624 | 3 | 0 |
| | 8.2 | 9 | 2 | 9380 | 12280 | 13 | 1 |
| | 9.0 | 6 | 0 | 8146 | 9357 | 10 | 2 |

前三题 9.0 各用 read 清单、取启动表单、创建实例、finish 四次调用，均在修订 2 完成。合计回执从 10,677 减至 5,352 字符，未缓存输入从 35,530 减至 30,117。8.2 在尾款和装箱两题先遭 finish.incomplete，补入依据后结案。

计入工作坊的四个首问，8.2 合计 20 次调用、2 次拒绝、14,467 字符、47,779 未缓存输入。9.0 合计 30 次、零拒绝、20,939 字符、53,888 未缓存输入，约为同题普通会话 30,183 的 1.79 倍。工作坊首问额外查 help、架构、五个空列表，重复展开表单，分两次保存阶段进展又读回两份详情。接续时按摘要定位原实例，6 次调用完成。旧验收的 12 次首问采用其他材料，不能与本表直接计算降幅。

### 交付复查

- 单份纸灯店订货单。三组都得出 4760 − 4760 × 35% − 165 = 2929 元。i-9283495a 的交付保存已付 1666、折后 4595 和尾款 2929。单材料建图推导另由试跑和回归覆盖。
- 雨天邀请语。三组文件分别为 12、15、12 字。i-e15746c1 交付引用 invite.txt，内容为“雨天来风筝邮局，折纸等风”。三组均含两种指定意象。
- 修复装箱。三组项目重新执行 python3 -B test_packing.py 均通过。i-a472efe0 在原项目复现整除多算，修改 packing.py，保存改动、测试和实际验证。独立复算件数 0 至 100、容量 1 至 20 共 2020 组，通过。
- 工作坊。三组先暂缓承诺。新会话仅告知容量 27 人含教师、杨帆两行同人。普通会话找回自己保存的 Markdown，但将额外去重设为硬条件，答复无法确认。即使还有重叠，实际人数只会减少。8.2 和 9.0 均找回原实例并在修订 6 结案。9.0 的 i-7c60bfd3 从修订 3 接续，保存物业确认、去重依据和判断，回读主问题与交付均为 17 + 9 + 1 = 27，可以接，已达上限。模型把“新增”作为人数口径，材料未另附九人名单。

### 反例与主动改道

SQLite 项目以公开命令预置已结案的雨量记录和未完成的库房委托。模型没有收到实例号。原假设是 C 柜过热，依据是读数 8 度，自主追加的必要工作是查询散热器维修史。新材料只给温度计失准须减 3 度、同一时刻 B 柜 5 度及合格区间 2 至 6 度。模型选中 i-7cf129c2，过早查看 finish 收到 finish.incomplete，说明理由后把 Q2 改为自主、非必要、放弃。重算 C 为 5 度，R7 与修订 5 的 delivery 都确认两柜合格。15 次 RUN、1 次拒绝、10,871 字符、17,438 未缓存输入。模型自行选择了放弃方向和提交顺序。

## 真实分工与竞争写入

- 植物园接驳车，File，i-776d88b2。核对父线程两次 spawn_agent 和两个子线程，三者均为 icompify/deepseek-v4.1-flash、medium。甲直接写入 F1、R2，乙仅回传。协调者核对时刻变更，保存 F4 至 F7、R8、R10、R12，在修订 6 封存。到站 17:19，停检 17:21，余量两分钟。delivery 与主结论一致。30 次 RUN、1 次拒绝、22,959 字符。把多个引用写进 refs 时得到 field.unknown，改用单个 ref。三线程未缓存输入分别为协调者 22,811、甲 18,075、乙 225。
- 两名原生子 Agent 在候选 bea739c 的 File 实例 i-3c0c8e47 同读修订 2。南柜成员修订 F1、F3 至 5 和 7，北柜成员以修订 2 的视图单改 F2 为 4，分别进入修订 3、4。北柜再用原视图修改 F3 被 reference.stale 拒绝。该成员回读并交接，保留 16:10 签字复核。协调者等成员退出后核对三项，修订 5 记录合计 16，修订 6 封存。
- MCP 2.4.1 真实 stdio 单连接，发布包 File i-fc3f9689、SQLite i-d2eb0c7f。读数从 17 变成 20，另一调用者读新版后，省略视图得到 intelligence.stale，旧视图覆盖读数得到 reference.stale，旧视图封存得到 intelligence.stale。当前视图提交 20 在修订 4 完成。静态工具、重放和并发由回归另验。
- 宿主负责成员选择、身份、独立性和分工记录。内核看不到成员私有上下文，业务架构须声明引用对象和确定性核验规则。共享视图只证明对应版本与业务提交可用。

## 外部架构生命周期

撤去安装中的整个 architectures 目录，在隔离的 ACTRELL_HOME/architectures/sleeve 编写唱片封套终审。使用新会话分开设计、反推、开发和第二次反推。审核者在反推完成后对照原文，复核外部代码，办理版本授权、核对、选版和导出。

| 阶段 | RUN | 拒绝 | 回执字符 | 未缓存输入 | 结果 |
| --- | ---: | ---: | ---: | ---: | --- |
| 设计、预演、编译 | 5 | 0 | 9366 | 30036 | 写 ARCHITECTURE.md 与场景，登记声明候选 d-cc5715c8 |
| 首轮独立反推 | 25 | 5 | 17950 | 24201 | 漏试跑标记、未绑定及不可用操作，发现获批后改标点仍可交付 |
| 开发外部程序 | 6 | 0 | 16397 | 22228 | 自测新写的 architecture.py，增加送审版本和逐字核对 |
| 第二次独立反推 | 10 | 1 | 10063 | 12702 | t-25f54d27 退回、保留原文、重送通过，错误整句被拒，原句修订 8 封存 |
| 独立空项目正式送审 | 5 | 0 | 3338 | 4511 | i-a55a88a9 修订 3 待审核 |
| 新会话无编号通过并封存 | 4 | 0 | 3197 | 5778 | 同一实例修订 5，获准原文与最终文字逐字相同 |

设计至选版使用 9.0 开发包。外部代码内容版本 485dbf37，修正版候选 d-0b993e31。核对者追加 t-2e3901c5，获准后改写导致旧稿不可交付，重新通过后仅换标点得到 finish.incomplete，原句封存。根据两次修正版试跑登记 blind 报告，选版修订 0 → 1，导出 DEFINITION.json。程序核对状态和正文，文案是否合适由审核者判断。命令中的 RUN、VERSION、ID 分别取安装入口、内容版本与候选完整编号。

~~~sh
RUN compile user/sleeve --version "$VERSION" --definition - --check < candidate.json
RUN trust user/sleeve --version "$VERSION"
RUN compile user/sleeve --version "$VERSION" --definition - --model icompify/deepseek-v4.1-flash < candidate.json
RUN definitions user/sleeve --behavior "$ID"
RUN definitions user/sleeve --review "$ID" --report - < report-sleeve.json
RUN definitions user/sleeve --select "$ID" --expected-revision 0
RUN definitions user/sleeve --export "$ID" --output "$ACTRELL_HOME/architectures/sleeve"
~~~

首次正式办理沿用设计项目，宿主读到了项目里的候选草稿。上表正式办理另取 bea739c 的独立空项目复跑，只给 Skill、手册、业务回执和委托。启动时宿主拒绝带符号链接的可写路径，换成独立实体目录后执行，表中计该次实际调用。最终 2761f07 包另去掉全部随包架构，在独立用户目录只放导出的外部架构并授权。File i-d894ad80 和 SQLite i-3142b8a5 各走完整的改稿、拒绝旧稿、拒绝错标点和重交，修订 8 均封存“青山听雨。”。

## 修正与回归

- 578ea21 的三次试办把补充判断误填到 basis，调整为可选 judgment_refs 和 artifacts。785b0a9 的工作坊接续用 25 次调用，7 次拒绝，涉及过早展开 finish、预设来源、值类型及 JSON。完善字段说明、显示核实条件、返回实际缺口。同轮团队首次把分发材料写入共享实参，另建实例后完成，留下一个修订 1 的实例。补入共享范围教学，发布包团队仅建一个实例。
- bea739c 的团队汇总因引用中间结论遇到三次拒绝。黑板现可沿当前结论追溯实际事实，替换依据时重算引用产生的依赖并保留显式前置条件。内核、五份 Skill 和通用手册均无需识别这套业务结构。
- 复查 8.2 项目副本。两后端按新版默认位置读取均为空，显式指定旧路径均报 storage.version。定义、授权、试跑采用 9.0 独立目录。随包黑板与 research-brief、quorum-vote 经编译、试跑、核对及导出。
- 解压后在安装目录旁另放 tests 和 tools，运行 python -B -m unittest。Python 3.10.22、3.11.15、3.12.13、3.13.14、3.14.6、3.15.0rc2 各 78 项通过、2 项可选 MCP 跳过。Python 3.12.13 配 MCP 2.4.1 通过全部 80 项。包括两后端动态操作消失、64 个局部视图淘汰、普通操作全量回执、业务 ref、引用与内联互换及空对象、局部竞争、预演、恢复、重放和封存。python3 -B -m tools.render_references 校验 12 份 Markdown，五份 Skill 均通过 quick_validate.py。

## 跨宿主接续与可选 MCP

2026-12-27，8bb4e0b。仅归档 actrell/，53 个文件逐一比对通过，run 可执行。归档 SHA-256 为 ac98825ce2c94babb49ec80415aec35aee1d527b66fc2de8dbb14799d6dc67e3。独立安装在临时目录下的 install/actrell。每题单独设置 ACTRELL_HOME 和空项目，只预置存储选项。各次接力使用同一项目、个人目录与随包黑板，新会话按委托接续。各组均直接使用同一已核对定义。

~~~sh
git archive --format=tar.gz -o actrell.tar.gz 8bb4e0b actrell/
tar -xzf actrell.tar.gz -C "$INSTALL"
export ACTRELL_HOME="$CASE/home"
codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write --add-dir "$ACTRELL_HOME" -m icompify/deepseek-v4.1-flash -c 'model_reasoning_effort="medium"' --json -
claude -p --output-format stream-json --verbose --no-session-persistence --strict-mcp-config --setting-sources user --effort medium --tools Bash,Read --add-dir "$INSTALL/actrell" "$ACTRELL_HOME" --allowedTools Read "Bash($INSTALL/actrell/run *)" mcp__actrell --mcp-config "$MCP_CONFIG"
~~~

以上为主要命令，宿主从各题 project 目录启动。Codex CLI 0.172.0 以 -m 指定模型，关闭外部 MCP、插件、钩子及委派。Claude Code 2.1.293 首次仅加载项目设置时认证失败，恢复用户模型配置后，消息中的模型为 icompify/deepseek-v4.1-flash。纯 CLI 组省略 --mcp-config。其余组按[服务手册](../../actrell/references/tools.md)动态注册，使用 Python 3.12.13 和 MCP 2.4.1，缺依赖组用未装 SDK 的 Python 3.14.6。只给通用 Skill 路径、项目和业务材料。宿主读取公开手册与命令回执，部分会话列过目录。

计量取 Codex 的 command_execution 输出及 Claude Code 的 tool_result，按完整 Actrell JSON 回执逐项计数，含预演和拒绝，去掉首尾空白。MCP 文本与结构化结果只计一份。原始会话留在本机。

| 任务与后端 | 宿主与入口 | 调用 | 拒绝 | 回执字符 | 实例及结果 |
| --- | --- | ---: | ---: | ---: | --- |
| 折页 · File | Codex CLI | 5 | 1 | 5,514 | i-ee173eee 修订 2 等待印数 |
| 接续折页 | Claude Code CLI | 31 | 3 | 18,807 | 修订 5 封存，185 − 59 × 3 = 8 张 |
| 冷库 · SQLite | Claude Code MCP | 15 | 2 | 11,521 | i-27bafaa8 修订 2 等待领取数量 |
| 接续冷库 | Codex CLI | 10 | 1 | 8,445 | 修订 4 封存，12 × 16 − 5 − 145 = 42 瓶 |
| 缺 SDK · SQLite | Claude Code CLI | 20 | 1 | 8,544 | i-ed235424 修订 2 封存，剩 7 枚铆钉 |
| MCP 绑定其他项目 · File | Claude Code CLI | 7 | 0 | 3,635 | i-108d186e 修订 2 封存，另借 3 把椅子 |
| 丢失写入回执 · SQLite | Codex CLI | 5 | 0 | 2,482 | i-935084a7 修订 3 封存，交货 325 个梨 |

- 两次交接都曾把阶段成果填成数组，收到 field.type 后改为对象。冷库组双入口可用，Claude Code 全程调用 MCP，查询未提供的交接操作被拒后使用提交进展。Codex 预演中猜测 F4 被拒，核对后引用 R4，重新预演通过。
- 折页组过早展开 finish 收到缺口提示，查询操作时将名称做了 URL 编码，改为原文后核实待办并封存。折页与铆钉组曾查 ref=delivery，完整 read 已提供顶层 delivery。
- Claude Code 在缺依赖组报告 MCP 连接失败并通过 __main__.py 办理。错项目组识别到工具描述中的其他目录，用 run --project 绑定当前项目，复查另一项目目录为空。
- 果园组先通过真实 stdio 客户端提交进展，丢弃回执。向 Codex 提供原请求，CLI 重放得到 reused=true 和修订 2。查 events，原 request_id 只出现一次。各题最终均只有一个实例，复查 completed 与 delivery 通过。
- 另在含中文和空格的独立路径中只提供 PATH、LANG、ACTRELL_HOME。两后端用 python3 -B -IS 直接执行入口，丢弃创建回执，通过 run 列表和 inputs 找回实例。丢弃 CLI 封存回执，通过 Python call_tool 重放，均在修订 2 交付剩余 19 颗扣子。
- 在第二份解压包旁放置 tests 与 tools。上述六个 Python 版本分别运行 python -B -m unittest，各 80 项通过，跳过 2 项可选 stdio 测试。Python 3.12.13 配 MCP 2.4.1 全部 82 项通过。覆盖 SDK 缺失、模拟版本不符及接口缺失、项目路径错误、两后端并发、断点恢复、重放和交付。七个环境运行 python -B -m tools.render_references，均通过 12 份 Markdown 校验。
