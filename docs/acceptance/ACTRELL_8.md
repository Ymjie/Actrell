# Actrell 8 宿主验收

2026-12-26 至 27 日。Codex CLI 0.172.0，指定 `wb2api/deepseek-v4.1-flash`，推理强度 medium。命令为 `codex --no-daemon -a never exec --ephemeral --ignore-user-config --skip-git-repo-check -s workspace-write --add-dir "$ACTRELL_HOME" -m wb2api/deepseek-v4.1-flash -c model_reasoning_effort=medium --json`，另传本机提供商、公开材料范围和委托。临时会话 JSONL 未回传服务端模型标识。每次接续另起会话。关闭委派，同一 Agent 分次履行业务角色，检查的是架构记录中的经办人与复核人。

## 独立安装

- `git archive --format=tar.gz -o actrell.tar.gz 150c417 actrell/`，解压至独立目录。归档含 47 个文件，50,582 字节，SHA-256 为 `f439edf85730839740d3660a51a10df8ba9aba1633c2b3a07703efbf29793a45`。逐项核对文件清单、字节和执行位。
- 每组使用独立 ACTRELL_HOME 和空项目，项目仅预置 .actrell/config.json。定义在 ACTRELL_HOME/definitions/8.0，试跑在 trials/8.0，正式实例在项目 .actrell/v8/instances，黑板数据库在 .actrell/v8/data/实例号。原始会话仅留本机。
- 调用次数及回执字符来自计数入口。每次取成功 stdout 或失败 stderr，去掉首尾空白后计一次。包含宿主试跑和拒绝，不计外部核对、授权、导出或测试脚本。

## 从原文构建与办理

使用 `787027a` 独立安装包。新架构由宿主从 ARCHITECTURE.md 提取。使用 `RUN compile NAME --version VERSION --definition - --check` 静态检查，审核生成程序后由验收方执行 `RUN trust NAME --version VERSION`。宿主去掉 --check 登记，带 definition_id 和 trial=true 启动试跑，核对后用 `RUN definitions NAME --select ID --expected-revision REV` 选版。正式办理走 [JSON 三入口](../../actrell/references/cli.md)。

| 场景 | 后端 | 调用 | 拒绝 | 回执字符 | 正式封存 |
|---|---|---:|---:|---:|---|
| 社区通知，原文 | File | 5 | 0 | 1,507 | 修订 2，保留周六 9–11 时和书画馆一层 |
| 陶艺展签，声明 | File | 21 | 2 | 8,970 | 修订 4，潮声，展位 16 |
| 工具包核算，随包黑板 | SQLite | 13 | 1 | 11,917 | 修订 11，需求 48，实存 47，短缺 1 |
| 展厅补助，原文、声明与 Python | SQLite | 40 | 5 | 28,489 | 修订 11，两单 168 + 250 = 418 元 |
| 自组织工作坊，动态 Python 操作 | File | 36 | 5 | 28,561 | 修订 8，30 桌安排 26 桌，余 4 桌 |

- 展签候选 `d-6dc43c5174a6…` 只用 flow，试跑拦住提前封存及展位号 0，走通退回修改。黑板把 relation 误填成对象，依照 field.type 改为字符串。
- 补助与工作坊各自生成 ACTRELL_HOME/candidate.json 和 architectures/名称/architecture.py。补助 `user/studio` 使用 flow 控制顺序，模型判断公益目的，程序自动按明细的八成向下取整，上限 250 元。初稿中退回后保留经办人的文字与重新分派的流程冲突，核对后修正指引，选版 `d-423e97290bc9…`。试跑拒绝错误总额。正式修订 3 交接，新会话改正同人复核及明细中字符串“146”。
- 工作坊 `user/workshop` 选版 `d-915fb77c892e…`，根据任意多份工作的状态生成操作，无固定全局阶段。试跑拒绝依赖未满足的提交。修订 5 交接，接手续办时拒绝自审，改由另一角色复核。首个办理会话在登记时读了生成的 Python 候选，另做下述纯执行业务验收。
- 遇到管理命令误带 --json、架构名误用标题、compile 只传版本或传空定义。已补充手册和错误提示，交付包复验三类诊断。交付包重开以上五个正式实例，均读回交付并拒绝封存后写入。

## 交付包复验

用 `150c417` 导出并复用上述两份选定定义，核对内容版本、重新授权，换用另一后端和新项目。每组两个新会话，命令记录只出现通用 Skill 和 start、read、act。接手续办时先用 read 空对象定位实例。

| 场景 | 后端 | 调用 | 拒绝 | 回执字符 | 交接与封存 |
|---|---|---:|---:|---:|---|
| 补助 | File | 17 | 2 | 7,808 | 修订 3 → 11，拒绝自审和重复受理，197 元明细补 157 元，366 元明细补 250 元，共 407 元 |
| 工作坊 | SQLite | 17 | 2 | 12,396 | 修订 5 → 8，拒绝上游未通过时提交和经办人自审。4 排各 9 桌，预约 31 桌，余 5 桌 |

两组正式回执均为 completed=true。独立读回补助事件与两项工作的依赖、经办人和复核人，封存后写入均返回 instance.sealed。再用去掉整个 architectures 目录的安装副本，仅挂载新建的外部配色架构。两种后端均能连续发布两次，修订 5 仍为 open，按 events 读回两份方案，操作只有 add 和 publish。

## 回归

- 对独立安装包执行 `python -B -m unittest`。Python 3.10–3.15 各 51 项通过，缺可选 SDK 的 1 项跳过。Python 3.12 + MCP 2.4.1 全部 52 项通过。另在 MCP 1.12.0、1.30.0、2.0.0 执行 `python -B -m unittest tests.cases.test_mcp` 均通过。
- File、SQLite 覆盖并发、请求重放、提交前后中断、恢复、预演和封存。`python3 -B -m tools.render_references` 校验 9 份 Markdown 和随包定义。
- Ruff 的 E4、E7、E9、F 检查通过。默认全量检查剩 49 条，基线 05050a6 为 50 条。按文件、规则和消息比较无新增。
