# 随包开发资料与项目架构验收

- [x] 按业务边界重命名五个架构，统一版本 1.0，分离私有业务支持和公共原子。Python 3.12 回归 77 项。
- [x] 随包提供能力索引与各模块的接口说明，校验声明和文档一致。
- [x] 验证内核、组合、临时项目测试模板和综合例子。
- [x] 从归档独立验收真实 Agent，执行多版本回归。

## 归档与回归

从 `13d5d34` 用 `git archive --format=tar.gz -o trellis.tar.gz HEAD trellis/` 生成归档，解压到空项目 `.agents/skills/`。归档含 53 个文件，包含启动器、Python 运行代码、模块页、索引、开发资料与示例。根目录维护文件、回归用例、缓存和实例数据均在发布目录外。Skill 格式校验通过。实测前后逐个对比安装文件路径和 SHA-256，一致。

Python 3.10、3.11、3.12、3.13、3.14、3.15.2 各运行 82 项回归，全部通过。覆盖精简包、CLI、原子、架构、组合、事务和持久化。资料测试按发现结果比对接口页，检查通用指引与具体能力名的耦合、当前仓库指南及随包文档的链接和锚点。测试从 Markdown 取出计数器、组合、测试模板、交付审批与核验代码，在独立项目运行，复制到另一目标项目后通过配置自动登记和 CLI 重新打开。

## 独立 Agent 验收

Codex CLI 0.172.0，模型 `wb2api/deepseek-v4.1-flash`。用 `codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write` 从空项目运行，记录 JSONL 事件。只提供已安装的 Skill 和自然语言需求。要求按随包 Markdown 和示例自行选择实现、设计正反例、临时验证、正式登记并跨进程接续。

需求为实验室多台器材独立借还，空闲才能借出，本次借用人才能归还。每轮各登记一次外观和功能检查，全通过才可再借，否则进入维修。保留历次记录。创建 A01、B02，借出 A01，重开后登记归还并停在待检查。

- 入口为项目内 `SKILL.md`。命令事件中通过 `rg --files` 列出安装文件，用 `cat` 阅读 `references/authoring.md`、`capabilities.md`、`composition.md`、`testing.md`、`examples/full-stack-release-approval.md` 及 `atoms/` 下三个 Markdown。未观察到读取 Trellis 实现源码的命令。
- 通过 `run config`、`run instances` 核对项目。自行选择修订与转换两个原子，按器材保存各轮检查记录。候选文件写入 `.trial-equipment/`，用 `PYTHONPATH="$PWD/.agents/skills:$PWD/.trial-equipment" python3 -B .trial-equipment/tests/test_equipment.py` 验证。CLI 用 `--project .trial-equipment --register trellis_architectures.equipment` 先后运行 `architectures equipment-loan` 和 `activate equipment-loan`。
- 正式文件为目标项目的 `trellis_architectures/equipment.py`、`tests/test_equipment.py`、`.trellis/config.json`。用 `PYTHONPATH="$PWD/.agents/skills" python3 -B -m unittest discover -s tests -v` 运行 4 项测试并独立复跑，均通过。覆盖非本人归还、重复检查、双项结果、再次借用、维修、历史、预演、重试、冲突与隔离。
- 自动加载后运行 `architectures equipment-loan`、`activate equipment-loan`、`execute ID borrow`、`context ID`、`execute ID return_equipment`、`context ID` 和 `instances`。两次写入都指定请求 ID 和预期修订号。目标项目只有一个正式实例 `i-3f0db65f7980405092df113886f7d416`，修订号 3。独立查询 `history` 核对小王借还记录，A01 等待首轮检查，B02 空闲。
- 另用临时 Runtime 把生成架构按 1.0 版作为两个独立部件挂载。东区借出、重开、归还、两次检查后恢复空闲，修订号为 5。西区同编号器材始终空闲，历史为空。生成项目与实测日志均留在仓库外。
