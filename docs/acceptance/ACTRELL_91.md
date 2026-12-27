# Actrell 9.1.0 独立安装与宿主验收

2026-12-27。基线 6ecc2d5，首轮包 f975740，点名与发布包 d590c7a。两次只归档 actrell/，各 54 个文件，解压后与对应 Git 内容逐一比对，run 执行位有效。每份安装另做一份移除 architectures/ 的副本。除黑板专项和完整回归外，宿主业务题均使用移除后的副本。

## 环境与计量

~~~sh
git archive --format=tar.gz -o actrell.tar.gz d590c7a actrell/
tar -xzf actrell.tar.gz -C "$INSTALL"
mkdir -p .agents/skills
ln -s "$INSTALL/actrell" .agents/skills/actrell
export ACTRELL_HOME="$CASE/home"
codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write --add-dir "$ACTRELL_HOME" -m icompify/deepseek-v4.1-flash -c 'model_reasoning_effort="medium"' -c 'notify=[]' --disable hooks --disable plugins --disable apps --disable multi_agent --json -
~~~

Codex CLI 0.172.0，使用本机提供商，按配置逐项关闭外部 MCP。模型名按实际 CLI 调用记录。每组独立项目和 ACTRELL_HOME，项目只预置 Skill 发现链接及所需的 SQLite 配置。每行均为新会话。宿主可用业务材料、通用 Skill 与链接的公开说明、架构原文和命令回执。编译者另使用自己的候选。验收方检查外部代码并在隔离库中授权。原始会话保留在本机。

按命令输出中的完整 JSON 回执计数，含预演、拒绝、重试和查询，字符去掉首尾空白。首次可用为从第一次调用到首份创建成功视图的累计调用数和回执字符。未缓存输入取会话 input_tokens 减 cached_input_tokens。各场景只取一次。外部复验和授权单独执行。

## 发布包实测

| 业务场景 | 后端 | 调用 | 拒绝 | 回执字符 | 首次可用 次 / 字符 | 未缓存输入 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 译稿退回、修订再送审 | SQLite | 12 | 0 | 6485 | 2 / 821 | 16335 |
| 只点名了解译稿校核 | SQLite | 2 | 1 | 1944 | — | 2915 |
| 登记钥匙领用并交接 | File | 8 | 1 | 4395 | 4 / 1489 | 17461 |
| 无编号接手归还 | File | 6 | 0 | 3518 | — | 5379 |
| 点名剧场候补放票跟踪 | File | 5 | 0 | 3343 | 2 / 1248 | 12966 |
| 点名个人库 returns | File | 5 | 0 | 3472 | 2 / 2585 | 10910 |

- 译稿和钥匙两题只提出业务需求，模型自主发现 Skill，分别生成项目 .actrell/v9/architectures/译稿校核.json 与 钥匙交接.json。只读通用 Skill、公开手册及命令回执。译稿 d-aa5963f7 有待送审、待终审、待修订和已通过四态。i-97622622 连续记录送审、退回、改译、重报和通过，修订 8 封存“晨雾”。另一个会话仅问方法，首次把 --project 放在子命令之后，收到 cli.arguments 后调整顺序，用 RUN --project 项目目录 architectures 译稿校核 读出循环与交付条件。查后仍只有原来一个实例。
- 钥匙 d-1ef67cf7 把领用、交接、更正、归还和确认分开。预演漏填自己声明的“委托”，收到 field.required 后补齐。i-a8805086 修订 3 等待归还。新会话只给仓名和补件，通过 read {} 找到原记录，查 events 核对领用，登记归还时间 2026-12-28 09:45，确认后在修订 6 封存。
- 剧场项目已有两个已封存实例。用户只点名方法，宿主用 start {"name":"剧场候补放票跟踪"} 取表单，按返回的 project/剧场候补放票跟踪 新建周六晚场。i-18b85cd9 修订 4 交付 283 − 12 − 194 − 8 = 69 张。复查三场定义均为 d-eabe3812，实例号互异，前两场仍为 35 张和 37 张。
- 个人库先查 RUN architectures returns，再用 start {"name":"returns","inputs":{"领出数量":19}} 创建 i-21135948。归还 4 件和 15 件，修订 4 封存。该程序的 finish 定义为空对象，实际归还数量保存在事件中。与第一笔 17 件核对，两个实例分别归零。

## 首轮包与改进依据

| 任务 | 后端 | 调用 | 拒绝 | 回执字符 | 首次可用 次 / 字符 | 未缓存输入 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 直接算余量 | File | 0 | 0 | 0 | — | 7991 |
| 剧场首问 | File | 3 | 0 | 1348 | 3 / 1348 | 17366 |
| 剧场无编号接手 | File | 5 | 0 | 3060 | — | 4402 |
| 剧场同项目再办 | File | 8 | 0 | 4144 | 5 / 2057 | 7952 |
| 展品授权 | SQLite | 10 | 0 | 5072 | 2 / 899 | 20230 |
| 器材程序设计与静态检查 | File | 3 | 0 | 2746 | — | 22653 |
| 登记、试跑、自核、选版及正式归还 | File | 23 | 1 | 12550 | 7 / 5449（试跑） | 19965 |
| 显式双图黑板 | SQLite | 13 | 1 | 12136 | 2 / 3015 | 21386 |

- 简单题读通用 Skill 后直接给出 6 × 8 − 14 = 34 支，实例数为零。剧场与展品题都未点名工具。剧场首问在 i-ce461733 登记乐观上限 47 张，下一会话扣除停用 12 席，修订 4 封存 35 张。另一场复用相同定义，i-124a5a00 封存 37 张。模型初版把场次和楼层都定为必填，再办时填入待补说明。通用 Skill 补入必填字段的选择依据。首轮包短名无法找到项目声明，发布包改用跨库名称解析。
- 展品授权流转.json 的 d-4c6e6379 规定四态、独立重报和版权方同意。i-20f94b5a 从门票退回，重报公益导览墙并获准，连续五次 act 后在修订 6 封存，中间没有 read。宿主另查清单、历史和最终结果。
- 模型生成 ACTRELL_HOME/architectures/returns/ARCHITECTURE.md、architecture.py 和个人目录的 candidate.json。程序通过归还批次复算余额。内容版本 4c5d1e38，候选 d-c734892c。试跑 t-0c666af6 领出 8 件，归还 6 件后尝试再还 3 件被拒，读回仍欠 2 件，改还 2 件后封存。零维护写入，自核通过后选版，正式 i-f968a24d 领出 17 件，归还 6 件和 11 件，在修订 4 封存。
- 黑板 i-e8fd5207 初判剩余 57 枚，质疑库存是否包含展柜样品。更正时猜测材料短号，收到 reference.unknown 和数组字段修复信息，核对引用后重交。修订 6 封存 88 − 4 − 31 = 53 枚。通用 Skill 补充引用使用规则。

程序核对主要命令如下，VERSION、ID、REV 取对应回执。报告实际经标准输入传入，下文以 report.json 表示。

~~~sh
RUN compile user/returns --version "$VERSION" --definition - --check < "$ACTRELL_HOME/candidate.json"
RUN trust user/returns --version "$VERSION"
RUN compile user/returns --version "$VERSION" --definition - < "$ACTRELL_HOME/candidate.json"
RUN definitions user/returns --behavior "$ID"
RUN definitions user/returns --review "$ID" --report - < report.json
RUN definitions user/returns --select "$ID" --expected-revision "$REV"
~~~

## 独立回归与复查

- 用发布包通过 instances、read 和 ref=events 逐一复核九个正式实例的封存结果。直接作答的算术题没有创建实例。四份项目声明分别以短名另开隔离试跑，初始阶段提交 finish 均收到 action.unavailable、当前菜单和修订 1，拒绝后没有新增事件。
- 基线 6ecc2d5 的 File i-1959ee84 和 SQLite i-a9fa7062 分别登记 3 排各 7 托。移除随包架构的 9.1 安装用原实例快照接手，两个旧视图号一致性检查通过，修订 4 均封存 21 托。切换完整安装重放取得 reused=true，再用 9.0 读回封存结果。
- 独立安装副本旁另放 tests、tools。Python 3.10.22、3.11.15、3.12.13、3.13.14、3.14.6、3.15.0rc2 分别运行 python -B -m unittest，各 85 项通过，3 项可选 stdio 跳过。Python 3.12.13 配 MCP 2.4.1 全部 88 项通过。覆盖并发创建与修订、重名歧义、局部竞争、视图淘汰、中断恢复、重放、依赖失效和撤销。七个环境均通过 python -B -m tools.render_references 的 12 份 Markdown 校验。五份 Skill 通过 quick_validate.py。
