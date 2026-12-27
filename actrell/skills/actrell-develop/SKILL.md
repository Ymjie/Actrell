---
name: actrell-develop
description: 为具体 Actrell 架构开发 Python 扩展、智能行为、业务校验、状态和存储，调试动态操作与恢复。
---

# 实现具体架构

从已确定的架构原文和验证场景出发。按[作者指南](../../references/authoring.md)选择单文件或包，按[字段规格](../../references/contracts.md)提供表单。RUN 用本 Skill 真实目录往上两级的 run。

- 将判断写成面向业务的问题，给出局部版本化材料、原则和提交操作。保持合法选择可达，约束来自原文。让程序管理内部标识和关联。用声明处理确定的转换，动态行为由 observe 提供，act 消费结果，evaluate 复算交付条件。
- 在试跑中覆盖正常、改道、材料失效、错误输入和交接。检查相同 request_id 恢复、预演隔离及独立分支更新。自管数据与回执在同一业务事务保存。见[恢复](../../references/recovery.md)。
- 向[编译 Skill](../actrell-compile/SKILL.md)交付可加载的程序、资料、依赖和验证场景。重新取得内容版本并核对授权。
