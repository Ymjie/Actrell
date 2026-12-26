# 写一份能运行的架构

在项目根创建 `actrell_architectures/handoff/ARCHITECTURE.md`。目录名就是架构名，与安装包内名称保持唯一。无需注册。最小原文可以只有一段。

```markdown
# 交接
用户提供非空字符串 topic。整理交接要点，核对遗漏后用 finish 工作提交非空字符串 note。由执行者判断内容是否充分。
```

运行 `RUN architectures handoff`，宿主从原文提取以下定义，输入留到启动时绑定。

```json
{"goal":"整理交接要点","basis":["核对遗漏后用 finish 工作提交非空字符串 note"],"rules":["由执行者判断内容是否充分"],"inputs":{"topic":{"type":"string","minLength":1}},"kinds":{"finish":{"submission":{"note":{"type":"string","minLength":1}}}},"completion":{"final":"finish"}}
```

扩展时写清楚谁能做哪些工作、需要什么材料、提交哪些数据、何时换人复核、怎样确认交付。可用自然语言，字段和角色名称需要稳定时直接给出拼写。示例见[调研组织](../architectures/research-brief/ARCHITECTURE.md)和[定额投票](../architectures/quorum-vote/ARCHITECTURE.md)。

## 可选的精确声明

原文中的固定字段可以写进一个独立的 `actrell` 围栏。围栏内是一份合法 JSON 定义片段，起止行各用三个反引号且顶格。内核在发现时返回 fixed，登记前递归补入缺失键。数组和标量整项固定，冲突指明字段路径。其余字段由宿主按自然语言提取，遵守同一契约。适合需要跨不同输入复用的数量、覆盖、引用约束。只用自然语言时可完全省略围栏。

```actrell
{"kinds":{"finish":{"submission":{"note":{"type":"string","minLength":1,"required":true}}}}}
```

## 首次登记

发现返回 original、version、constraints、definition 和 extraction。宿主依据原文及[提取契约](contracts.md)整理 JSON，核对 basis、规则和验收。内核检查字段、引用关系、原文摘录及可选 Python 校验。原文语义与提取规则的对应关系由宿主负责核对。无法程序化又必须强制执行的条件填入 gaps，补充[约束](constraints.md)后重新提取。

首次成功验证后在项目 `.actrell/definitions/` 原子登记。版本覆盖原文、Python 文件路径与内容、提取协议版本。同版本并发登记只采纳一份定义，冲突时读取胜出的定义。修改架构内容可开启新版本。实例独立保存创建时的完整快照，接续使用实例 ID，查看 `context ID --ref original` 和 `--ref definition`。项目只需配置存储。安装升级时整体替换 Skill 目录。
