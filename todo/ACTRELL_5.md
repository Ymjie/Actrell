# Actrell 5.0

基线 8711152，Python 3.12 原有 82 项通过。

- [x] 统一数据契约、字段路径、绑定和嵌套校验。
- [x] Work、Result、Memory 和两种持久化后端。
- [x] 宿主协议、架构开发接口和组合。
- [x] 迁移五个架构并新增调研架构。
- [x] 随包资料、版本回归与独立 Agent 验收。

## 分阶段核对

- fc765bf 通过 34 项契约、运行时和 CLI 用例。fe8a56f 通过 25 项双后端、独立存储、事务和恢复用例。
- 89cad34 通过 54 项核心用例。05aa0db 完成六个内置架构，业务首轮 17 项通过。十题场景按 5、3、2 补位，最后单独提交简报。开放式调研允许追加动态字段与复核。
- 更新文档时发现综合示例的 current 查询与工作有效性钩子同名，统一使用 work_current。增加退回重提保留动态要求、拒绝复核后必答题继续缺失的回归。领取表单增加 continues 后，存储夹具同步复用内核表单生成函数。
- 运行 `python3.12 -B -m tools.render_references` 和 `python3.12 -B -m unittest`。Python 3.10、3.11、3.12、3.13、3.14 和 3.15.0rc2 分别通过 78 项。包括随包文档代码、独立安装、版本校验、跨进程并发、崩溃前后重试和组合回滚。

## 独立宿主验收

用 `git archive --format=tar.gz` 仅打包候选树 c3e1eb3f 的 actrell/，解压至仓库外空项目 .agents/skills/。入口为随包 SKILL.md。Codex CLI 0.172.0，`codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write -m wb2api/deepseek-v4.1-flash --json`。三次独立调用，命令事件只使用宿主协议，未观察到读取实现或存储的命令。项目与事件文件在临时目录 actrell5-snsf8lit 下。

- research 项目，first.jsonl。提供两张快递报价单。Agent 通过 architectures、activate、context、propose、advance、claim、submit 自行设计 quote_rows 对象数组，R1 中保存重量、两家总价和较便宜的一方。通过 context --ref R1 核对，memory 写入并重读交接记录。实例 i-44689b4b34c4489fbce8c1c73ef012ce，记忆 m-0eeed950aafa410a8a9ce03a5995ab44，停在简报创建之前。
- 同项目新会话，resume.jsonl。通过 context --memory 与 context --ref 接续，提议引用 R1 的整公斤核算，产生 R2，再提交引用 R1、R2 的简报 R3。1、2、3 公斤甲为 12、16、20 元，乙为 9、15、21 元。正式 advance 通过。封存后尝试预演记忆更新被拒绝，符合永久封存规则。另起进程确认修订 14、completed=true、advanced=false。
- second 项目，vote.jsonl。实例 i-9c3c20bd105144db9307daf2d26f3ea6。逐次推进、领取、提交两人投票、改票和封票。改票时缺少表单名，收到 field=form 后补充 --form vote 成功。独立推进复验修订 14、米饭 2 票、面条 0 票，completed=true。根据实测补充多表单与记忆封存提示。

## 最终归档

候选树 f2107b5d 中仅归档 actrell/，57 个文件。独立项目 actrell5-q_pdoxta 下 sqlite 和 second 分别使用 SQLite、File。通过随包 run 发现六种架构，启动指定问题的桌椅盘点，提议带整数 count 字段的工作，验证记忆恢复、同键提交回放、成果引用、简报与完成后重开。两个实例均为修订 10、sealed，再次推进 advanced=false。SQLite 实例 i-0d181d585563421e85b6f9f7b3a0daca，File 实例 i-fa012882c20a43c49dde36670a161fc5。
