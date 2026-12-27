---
name: actrell
description: 使用 Actrell 执行委托、保存进展、接续实例并核实交付。
---

# 用 Actrell 推进委托

在业务项目根目录操作。优先用 actrell_start、actrell_read、actrell_act。下文写作 start、read、act。工具直接传 JSON 对象。命令行把 RUN 换成本目录的 run。只有 start、read、act 使用 --json，后面跟完整对象。复杂引号用[标准输入](references/cli.md)。

## 启动或接续

- 延续已有委托时用 read。已知实例号直接读取。省略编号时用 read {} 列出 instances，再按需 read 核对目标、inputs 和当前状态。多个实例同样匹配时向用户确认。上下文压缩后同样接续。
- 新委托先 start {} 获取表单，再提交含 inputs 的对象创建。字段按本次回执填。open=true 可自行组织 inputs。空输入也要传 {"inputs":{}} 才创建。
- 想创建工作架构时按[设计 Skill](skills/actrell-design/SKILL.md)确定原文。收到编译提示时按[编译 Skill](skills/actrell-compile/SKILL.md)完成准备，接着办理原委托。

~~~sh
RUN read --json '{}'
RUN read --json '{"instance_id":"ID"}'
RUN start --json '{}'
~~~

ID 换成实际实例号。按委托选择所需命令。

结合用户目标和回执中的 goal、rules、observation、gaps 自行决定如何推进。focus 按操作名给出当前可处理的问题、上下文和指引。选用带 ref 的问题时先用 read 展开。模型在两次请求之间完成判断，结果通过同名操作提交。

## 读表单，提交一次操作

先做必要的实际工作，再按最新回执选择操作。假设回执摘录如下。

~~~json
{"instance_id":"i-…","actions":{"update/7":{"version":3,"data":{}}},"fill":{"update/7":{"data":{"count":"integer","labels":{"type":"array","items":{"type":"string"}}},"status":{"enum":["open","closed"]}}},"optional":{"update/7":["note"]}}
~~~

1. 从 actions 复制完整键作 action。把键下对象复制到 values，保留 _basis、version 等固定值和嵌套层级。
2. 按同名 fill 补齐 values。整数填 2，布尔填 true 或 false，数组填实际列表，enum 选一项，value 可填任意 JSON 值。optional 按需添加。shapes 说明嵌套结构，键末的 ? 表示可选，实际键去掉这个标记。空表单且没有 fill 就传 {}。
3. 命令行调用示例。原生工具直接传引号中的 JSON。

~~~sh
RUN act --json '{"instance_id":"i-…","action":"update/7","values":{"version":3,"data":{"count":2,"labels":["A"]},"status":"closed"}}'
~~~

把回执给出的引用（含 more 中的完整引用）原样传给 read 的 ref。需要操作详情时，给操作名加 action/ 前缀，例如 read `{"instance_id":"i-…","ref":"action/update/7"}`。

## 拒绝、恢复和交付

- 若把 2 写成了字符串，拒绝可能给出 `{"field":"data.count","expected":"integer","value":"2","template":{"version":3,"data":{"labels":["A"]},"status":"closed"},"fill":{"data":{"count":"integer"}}}`。以 template 为底稿，将 data.count 填成整数 2，重新提交上面的完整请求。数组修正按回执的下标定位。
- 按业务名称或回执里的短引用选择已有对象。遇到 reference.ambiguous 从 candidates 核对后选用 ref。版本冲突、reference.stale 或 intelligence.stale 时用 read 取得当前状态，重新判断和填写。响应丢失用相同 request_id 和原参数重放。interrupted 时执行 retry，values 填 {}。详见[恢复](references/recovery.md)。
- 先按架构判断本次成果是否结束整个实例。阶段交付用当前业务操作，回报结果、实例号和进展，后续用 read 接着办。已有流程的 phase 标明当前状态，read 的 ref=events 可查提交内容和阶段成果。
- 最终封存前核实用户要求和剩余 gaps。主 Agent 用 act 提交，action 填 finish，values 按最新表单填写。check=true 是预演。正式回执 completed=true 后按 delivery 答复用户，附实例号。

有独立并行工作、independent=true 或持续协作需求时读[多 Agent Skill](skills/actrell-multi-agent/SKILL.md)。
