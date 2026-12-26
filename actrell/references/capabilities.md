# 随包能力索引

按需求选择接口。每页给出模块路径、版本和使用限制。项目启用范围和启动默认值以目标项目配置为准。

## 原子

在项目架构中导入 Python 模块，每次 new 创建独立 JSON 分区。架构负责调用和公开结果。入口直接导入的原子模块可自动识别。多文件定义用 `used_atoms = (模块, ...)` 声明依赖，用 `authoring` 字符串说明扩展入口。

- [collection 1.0](../atoms/collection.md) 按标识收集输入，检查名单、数量和附加条件，满足条件后封存。

- [revisions 1.0](../atoms/revisions.md) 按对象追加修订，保留历史，跟踪确切来源和传递失效。

- [transitions 1.0](../atoms/transitions.md) 为每个对象独立维护状态，按同一张转换表发现、检查并执行操作。

## 完整架构

直接启动，或在项目中按版本引用。

- [research-brief 1.0](../architectures/builtins/research_brief.md) 围绕主题自主调研，按需覆盖必答问题，引用可追溯证据交付简报。

- [quorum-vote 2.0](../architectures/builtins/quorum_vote.md) 在固定选项中投票，每人可改票，达到人数门槛后可手动封票。

- [goal-acceptance 2.0](../architectures/builtins/goal_acceptance.md) 记录目标、进展、决策、成果和依据，按条件验收。

- [task-submission-review 2.0](../architectures/builtins/task_submission_review/README.md) 登记任务和提交，复核、退回或采纳结果。实际任务分派由调用者完成。

- [shared-workboard 2.0](../architectures/builtins/shared_workboard/README.md) 认领共享事项、更新事实、裁决异议并按条件验收。

- [independent-analysis 2.0](../architectures/builtins/independent_analysis.md) 两人先独立分析，再分轮公开与讨论，结束时可保留分歧。
