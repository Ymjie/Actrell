---
name: actrell
description: 按 Actrell 架构开展工作，接续实例、编译架构或组织协作。
---

# Actrell

RUN 是本目录 run，在业务项目根目录执行。优先用 actrell_start、actrell_read、actrell_act 原生工具。

- 新委托用 `RUN start NAME` 看原文和输入模板，再 `RUN start NAME '输入JSON'`（name、inputs，无参数传 {}）。仅原文可直接运行。需要编译结构化约束才读 [编译](references/compilation.md)。外部代码按版本取得用户授权。
- 接续或上下文压缩后直接 `RUN read ID`（instance_id）。缺材料用 `--ref 引用`，缺编号才列实例。
- 按目标和当前事实自主行动。选 actions 中的键作为 action，把对应模板填好作为 values，即 `RUN act ID 操作名 'JSON'`。长材料写项目文件，提交版本化相对路径。按 field、template 修正。见 team 才按需查[团队](references/team.md)。
- 有可独立并行的工作、需复核或持续协作时，读取[多 Agent Skill](skills/actrell-multi-agent/SKILL.md)，在宿主允许时主动委派子 Agent。
- 主 Agent 核对目标和依据后执行 finish。仅正式回执 completed=true 确认交付，按 delivery 答复并附实例号。中断时查[恢复](references/recovery.md)。
