# 写一份能运行的架构

在项目根创建 `actrell_architectures/handoff/ARCHITECTURE.md`。目录名就是架构名，与安装包内名称保持唯一。无需注册。最小原文可以只有一段。

```markdown
# 交接
委托人给出交接主题。执行者整理交接要点，核对遗漏后提交交接说明。由执行者判断内容是否充分。
```

架构作者写到这里就能交给宿主使用。宿主会从原文提取角色、工作和验收要求，给未命名的字段取名。下例是宿主的提取结果。

```json
{"goal":"整理交接要点","basis":["核对遗漏后提交交接说明"],"rules":["由执行者判断内容是否充分"],"inputs":{"topic":{"type":"string","minLength":1}},"kinds":{"finish":{"submission":{"note":{"type":"string","minLength":1}}}},"completion":{"final":"finish"}}
```

扩展时写清楚谁能做哪些工作、需要什么材料、提交哪些数据、何时换人复核、怎样确认交付。可用自然语言，与外部数据或 Python 协同的业务字段可保留已有名称。示例见[调研组织](../architectures/research-brief/ARCHITECTURE.md)和[定额投票](../architectures/quorum-vote/ARCHITECTURE.md)。

## 首次登记

发现返回 original、version、constraints、definition 和 extraction。宿主依据原文及[提取契约](contracts.md)整理 JSON，核对 basis、规则和验收。内核检查字段、引用关系、原文摘录及可选 Python 校验。宿主核对原文语义、可选分支、数组覆盖和正式引用。无法程序化又必须强制执行的条件填入 gaps，补充[约束](constraints.md)后重新提取。

首次成功验证后在项目 `.actrell/definitions/` 原子登记。版本覆盖原文、Python 文件路径与内容、提取协议版本。同版本并发登记只采纳一份定义，冲突时读取胜出的定义。修改架构内容可开启新版本。实例独立保存创建时的完整快照，接续使用实例 ID，查看 `context ID --ref original` 和 `--ref definition`。项目只需配置存储。安装升级时整体替换 Skill 目录。
