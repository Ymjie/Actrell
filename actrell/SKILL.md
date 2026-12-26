---
name: actrell
description: 按 Actrell 架构开展工作，接续实例、编译架构或组织协作。
---

# Actrell

RUN 是本目录 run，在业务项目根目录执行。优先用 actrell_start、actrell_read、actrell_act 原生工具。

- 新委托先用 `RUN start NAME` 看原文和输入模板，填好 inputs 后用 `RUN start NAME '输入JSON'` 启动。例如工具传 {"name":"editor","inputs":{"text":"原稿"}}，命令行写 `RUN start editor '{"text":"原稿"}'`。无输入写 {}。原文可直接用，需要结构化约束才读[编译](references/compilation.md)。外部代码按版本取得用户授权。
- 接续或上下文压缩后用 `RUN read ID`，缺编号才列实例。按最新 actions 直接行动。缺材料用 `RUN read ID --ref 引用`，需要选填字段时用 `RUN read ID --ref action/当前操作名`。
- 按目标和事实自主行动。选 actions 中的键作为 action，把对应模板填好作为 values，即 `RUN act ID 操作名 'JSON'`。按 field、template 修正。出现 team 时先读[团队](references/team.md)。长材料写项目文件，提交版本化相对路径。
- 有可独立并行的工作、需复核或持续协作时，读取[多 Agent Skill](skills/actrell-multi-agent/SKILL.md)，在宿主允许时主动委派子 Agent。
- 简单委托核实后直接 finish，record 仅在需要保存中间事实时使用。由主 Agent 确认，正式回执 completed=true 后按 delivery 答复并附实例号。中断时查[恢复](references/recovery.md)。
