---
name: actrell
description: 使用 Actrell 执行委托、保存进展、接续实例并核实交付。
---

# 用 Actrell 推进委托

在业务项目根目录操作。优先用 actrell_start、actrell_read、actrell_act，直接传 JSON 对象。命令行将 RUN 换成本目录的 run。长参数用 --json - 从标准输入传入。

- 追问、补充材料或结案都属于接续。已知实例号就 read 该 instance_id。接续时缺少编号，或不确定是否已有委托时，先 read {} 列出实例，再读取并接续相符的委托。多项同样匹配时向用户确认。
- 新委托先 start {} 查 inputs 的字段规格，再传实际 inputs 创建。open=true 可自由组织。空输入也传 {"inputs":{}}。
- 依据目标、规则和当前材料自主行动。actions 每项描述一件可做的事。按 fields 填实际 values，键末 ? 表示可省略，提交时去掉该标记。数组按示例结构填写，enum 选一项，= 后为固定值或默认值。ref 或 context_ref 可用 read 展开。
- act 使用实际实例号、操作名和作出判断时的 view_id。MCP 连接自动携带所见视图。mode=delta 只更新出现的内容，removed_actions、removed_observation 列出删除项。需要全貌时 read 实例。

~~~sh
RUN start --json '{}'
RUN read --json '{"instance_id":"ID"}'
RUN act --json '{"instance_id":"ID","view_id":"视图号","action":"操作名","values":{}}'
~~~

拒绝后按 field 和 need 修正保留的 values。同名对象从 candidates 核对。依据过期时重新读取并判断。中断后按[恢复手册](references/recovery.md)接续。

通过业务操作保存阶段成果，向用户交代结果、待办和实例号。整个实例可以结束时用 act 提交 action="finish"，values 只填 actions.finish.fields 声明的字段。以返回的 completed=true 确认封存。check=true 仅预演。

按需查阅[协作与独立复核](skills/actrell-multi-agent/SKILL.md)、[架构设计](skills/actrell-design/SKILL.md)或[编译准备](skills/actrell-compile/SKILL.md)。
