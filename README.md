# Actrell 6.2

Actrell 让宿主 Agent 从一份 Markdown 理解组织目标、角色与协作规则，自主设计工作并交付。内核提供统一协议、契约检查、复核、事务和接续。需要精确业务判断时，在原文旁添加 Python 约束。

## 安装 Skill

使用 Python 3.10+。从仓库根目录只归档 actrell/，解压到空项目的 Skill 目录。升级时整体替换旧目录。

```sh
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
mkdir -p .agents/skills
tar -xzf actrell.tar.gz -C .agents/skills
.agents/skills/actrell/run architectures
```

在项目中用 `$actrell` 指定任务或接续实例。也可从仓库运行 `./actrell/run --project 项目路径 architectures research-brief`。启动器在 PATH 和 uv 中查找 Python。原生 Windows 用 `py -3 -X utf8 actrell/__main__.py`。

## 创建架构

在 `actrell_architectures/<名称>/ARCHITECTURE.md` 写目标、初始化、分工、工作提交与完成条件。宿主首次读取原文，按内核契约提取 JSON 定义并绑定输入。相同版本在项目内复用。可参考[纯 Markdown 调研](actrell/architectures/research-brief/ARCHITECTURE.md)和[带 Python 约束的投票](actrell/architectures/quorum-vote/ARCHITECTURE.md)。

[宿主协议](actrell/SKILL.md) · [写架构](actrell/references/authoring.md) · [契约](actrell/references/contracts.md) · [约束](actrell/references/constraints.md) · [可运行 Python 示例](actrell/references/testing.md)

## 运行中调整组织

组织可以只有目标。宿主根据当前事实创建角色、登记可复用工作标准、记录决定和调整方向。必做事项独立于单份工作，交付前会检查它们的满足情况。开放组织可以直接选择多份成果，也可以在准备交付时追加工作。正式 advance 确认后封存。

运行 `context ID` 或 `advance ID` 获取决策摘要，按 operations 中的引用查询模板。首次登记时宿主核对原文与提取结果，按需选用通用能力。通过 `activate --replace` 修订提取定义，历史实例绑定独立快照。

## 维护大模型交互

Python 与 CLI 共用 [Interaction](actrell/interaction/)。内核计算有效契约、可用操作、缺口和拒绝原因。交互层用当前事实生成模型看到的说明、摘要和填写模板。常规措辞改 [guidance](actrell/interaction/guidance/)，信息选择和动态模板在对应渲染模块维护。见[交互维护手册](actrell/references/interaction.md)。

## 持久化与回归

项目 `.actrell/config.json` 可配置 `{"storage":{"backend":"auto","path":".actrell/instances","timeout_ms":5000}}`。auto 复用已有后端，新项目在支持 flock 的 POSIX 系统优先 file，其他环境使用 sqlite。实例绑定架构原文、提取定义和 Python 源码。只打开可信项目。6.2 使用新存储格式 File 62 与 SQLite AC62。已有旧项目可在配置中指定新的空存储路径，例如 `.actrell/instances-62`，再从原文提取定义。

从仓库根运行 `python3.12 -B -m tools.render_references` 以及 `python3.12 -B -m unittest`。见[变更记录](docs/CHANGELOG.md)和[验收记录](todo/ACTRELL_62.md)。
