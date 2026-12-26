# 维护宿主交互

业务语义归架构作者。可用操作、权限、绑定、冻结契约、完成判断和事务归内核。[交互层](../interaction/) 接收脱离事务的事实副本。Python 的公共异常保留原类型，读取 `error.violation` 获取机器诊断，读取 `error.feedback` 获取与 CLI 一致的修正回执。

| 想调整的内容 | 编辑入口 |
|---|---|
| 定义提取与启动 | [extraction.md](../interaction/guidance/extraction.md) 与 [discovery.py](../interaction/discovery.py) |
| 原生工具描述与 Schema | [tools.md](../interaction/guidance/tools.md) 与 [schema.py](../interaction/schema.py) |
| 操作、CLI 帮助、工作说明 | [operations.md](../interaction/guidance/operations.md) |
| 字段说明和填写模板 | [contracts.md](../interaction/guidance/contracts.md) 与 [forms.py](../interaction/forms.py) |
| 能力解释 | [capabilities.md](../interaction/guidance/capabilities.md) |
| 状态摘要与信息排序 | [context.py](../interaction/context.py) |
| 拒绝说明、缺口与修正模板 | [recovery.md](../interaction/guidance/recovery.md) 与 [feedback.py](../interaction/feedback.py) |

自动展开上限集中在 [budget.py](../interaction/budget.py)。工作与交付回执只按该修订引用的不可变成果展开材料。指定记忆时从同一快照读取在途工作。完整契约、简表与修正模板共用内核字段、授权和版本事实。

## 改动与验证

每个二级标题是一个唯一标识。现有标识可直接改正文，保留 `{{参数名}}`。新增标识及参数时更新 [sections.py](../interaction/sections.py)。拒绝说明的第一段解释原因，第二段给出修正方法。实际值、授权、版本及有效引用从结构化事实读取。业务自由文本原样传递。

每次创建 Runtime 时校验随包资料，计算交互版本。通过 CLI 新进程或新建 Runtime 应用更新。检查 `interaction_version`，架构内容版本 `version` 与 `contract_version` 独立。资料或渲染异常时，`interaction_error` 随原结果返回。先看 accepted 和修订号，写入已成功时可用同一请求编号重放。

从仓库根运行 `python3 -B -m tools.render_references`、`python3 -B -m unittest tests.cases.test_interaction tests.cases.test_agent tests.cases.test_tools` 及完整回归。先用冻结的错误、工作和状态数据验证，再仅归档 actrell/，用同一架构原文与业务任务在独立项目复测。记录提取、同类误填、修正调用数、查询次数、回执长度与最终完成情况。
