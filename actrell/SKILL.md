---
name: actrell
description: 使用 Actrell 执行委托、保存进展、接续实例并核实交付。
---

# 用 Actrell 推进委托

在业务项目根目录操作。优先用 actrell_start、actrell_read、actrell_act。下文写作 start、read、act。工具直接传 JSON 对象。命令行把 RUN 换成本目录的 run。只有 start、read、act 使用 --json，后面跟完整对象。复杂引号用[标准输入](references/cli.md)。

~~~sh
RUN start --json '{}'
RUN read --json '{"instance_id":"ID"}'
RUN act --json '{"instance_id":"ID","action":"finish","values":{}}'
~~~

ID 换成实际实例号。最后一行适用于 finish 空表单。

## 启动或接续

- 创建工作架构时按[设计 Skill](skills/actrell-design/SKILL.md)确定原文。收到编译提示时按[编译 Skill](skills/actrell-compile/SKILL.md)完成准备，接着办理原委托。
- 新实例先 start `{}`。若返回 `{"inputs":{},"fill":{"task":"string"}}`，就 start `{"inputs":{"task":"用户的实际委托"}}`。字段按本次回执填。open=true 可自行组织 inputs。空输入也要传 `{"inputs":{}}` 才创建。
- 已有实例直接 read `{"instance_id":"实例号"}`。忘记编号才 read `{}`。查看 goal、inputs、rules，结合 observation 和 gaps 判断还需要做什么。接手先核对原始材料、单位和适用范围，修订矛盾的记录。上下文压缩后同样接续。
- focus 按操作名列出业务问题、相关材料和判断原则。带 ref 时先原样 read 展开。可根据用户目标和新发现选择方向、补充材料、提出反例或调整计划。先从 actions 复制对应底稿到 values（含 _basis），再补业务字段。intelligence.stale 表示相关依据已变，重新读取并判断。

## 读表单，提交一次操作

先做必要的实际工作，再按最新回执选择操作。假设回执摘录如下。

~~~json
{"instance_id":"i-…","actions":{"update/7":{"version":3,"data":{}}},"fill":{"update/7":{"data":{"count":"integer","labels":{"type":"array","items":{"type":"string"}}},"status":{"enum":["open","closed"]}}},"optional":{"update/7":["note"]}}
~~~

1. 从 actions 复制完整键作 action。把键下对象复制到 values，保留 version 等固定值和嵌套层级。
2. 按同名 fill 补齐 values。整数填 2，布尔填 true 或 false，数组填实际列表，enum 选一项，value 可填任意 JSON 值。optional 按需添加。空表单且没有 fill 就传 {}。
3. 例如已核实数量为 2、标签为 A 且事项已关闭，提交如下。

~~~json
{"instance_id":"i-…","action":"update/7","values":{"version":3,"data":{"count":2,"labels":["A"]},"status":"closed"}}
~~~

observation.refs 是资料引用，原样传给 read 的 ref。只有 actions 的键可加 action/ 前缀。缺字段说明或要展开 more 所列的完整引用时，read `{"instance_id":"i-…","ref":"action/update/7"}`。信息足够就用新回执继续，缺什么查什么。长材料保存在项目文件，核对后提交版本化相对路径。

## 拒绝、恢复和交付

- 若把 2 写成了字符串，拒绝可能给出 `{"field":"data.count","expected":"integer","value":"2","template":{"version":3,"data":{"labels":["A"]},"status":"closed"},"fill":{"data":{"count":"integer"}}}`。以 template 为底稿，将 data.count 填成整数 2，重新提交上面的完整请求。数组修正按回执的下标定位。
- 版本冲突先 read 最新事实，再重算。响应丢失用相同 request_id 和原参数重放。interrupted 时执行 retry，values 填 {}。详见[恢复](references/recovery.md)。
- 先按架构判断本次成果是否结束整个实例。阶段交付用当前业务操作，回报结果、实例号和进展，后续用 read 接着办。已有流程的 phase 标明当前状态，read 的 ref=events 可查提交内容和阶段成果。
- 最终封存前核实用户要求和剩余 gaps。主 Agent 用 act 提交，action 填 finish，values 按最新表单填写。check=true 是预演。正式回执 completed=true 后按 delivery 答复用户，附实例号。

有独立并行工作、independent=true 或持续协作需求时读[多 Agent Skill](skills/actrell-multi-agent/SKILL.md)。
