# 开发与发布

在仓库根目录使用 Python 3.10+。先读[系统架构](architecture.md)确定改动涉及的模块，再从实际调用入口复现问题。

## 本地验证

~~~sh
python3 -B -m tools.render_references
python3 -B -m unittest
~~~

第一条命令核对随包文档的相对链接、命令签名、请求模板、示例和内置架构的发布凭据。第二条命令运行测试套件。需要覆盖本地 stdio MCP 和受信签名时，在对应解释器环境中安装 `mcp>=2,<3` 和 `cryptography`。检查结果时记录跳过的用例和解释器版本。

- 修改运行协议时，同步更新[协议 Skill](../actrell/skills/actrell-protocol/SKILL.md)，从 CLI、Python 和 MCP 检查同一请求。
- 修改事务或扩展时，在 File 和 SQLite 上覆盖并发写入、中断恢复、原请求重放和最终交付。测试架构见 [fixtures](../tests/fixtures/)。
- 修改随包架构的原文、程序、资料或依赖时，重新编译、试跑、审核并导出。`DEFINITION.json`、`reviews/` 和可选的 `guidance/` 共同组成发布材料。[编译流程](../actrell/skills/actrell-compile/SKILL.md)

## 从已提交的版本打包

~~~sh
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
~~~

归档根目录是 `actrell/`，其中包含可执行入口、Python 包、通用及专项 Skill、公开手册和随包架构。仓库根部的 `tools/` 供开发者校验文档和分析宿主回执，包内的 `actrell/tools/` 提供运行接口。

## 独立安装验收

1. 按[安装指南](getting-started.md)将归档解压到新目录，指定独立的 `ACTRELL_HOME`。对 File、SQLite 分别建立空业务项目并注册通用 Skill。
2. 从项目外的安装入口运行[完整案例](examples.md)。核对项目绑定、阶段变化、领取、交付来源和封存结果。
3. 让真实宿主只凭通用 Skill、公开手册、架构原文和回执处理一个新的业务问题。换会话接续，检查误填修正、历史读取和最终 `delivery`。
4. 在[验收记录](acceptance/)中写明提交号、环境、实际命令、生成位置、调用与回执长度、拒绝原因和交付结果。原始会话和业务文件留在本地。
