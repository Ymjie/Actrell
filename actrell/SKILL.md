---
name: actrell
description: 用 Actrell 办理用户委托、共享成果、跨会话接续或结案。用户点名 Actrell 或指定既有实例时使用。
---

# 用 Actrell 办理委托

先弄清用户拿到什么才算完成，哪些条件必须满足，是否还要等后续消息。你负责解决问题。Actrell 保存可以接续的业务状态，并按选用的架构核实提交。**actions 列出此刻可提交的变化。** 在提交之间自主选择资料、工具、调查顺序与工作方法。

## 选择入口

先确定业务项目根目录。下文的 start、read、act 共用同一份 JSON 参数。跨入口沿用同一项目、ACTRELL_HOME、架构依赖和实例号。

1. 优先使用已接通的 actrell_start、actrell_read、actrell_act，直接传对象。先从工具描述或宿主配置确认固定项目与当前项目一致。宿主可能给工具名加前缀。
2. 工具缺失、项目不符或绑定不明、SDK 不可用或连接失败时，直接用 CLI。RUN 是本文件旁的 run，也可用 python3 加同目录的 __main__.py。示例为 `RUN --project "业务项目绝对路径" read --json '{}'`。长参数用 --json - 从标准输入传入。[命令与示例](references/cli.md)
3. 无命令权限时可由 Python 宿主绑定项目调用 call_tool。仅支持 MCP 的宿主若无法连接，报告具体故障并给出[安装与重连步骤](references/tools.md)。编译、授权、选版等管理操作由具备 CLI 或 Python 的宿主办理。

收到业务拒绝时按回执修正。写入时断线，先按[恢复手册](references/recovery.md)查明结果。切换入口后重新 read 取得当前视图。

## 找到这件事

- 追问、补件、纠正或结案时，已知编号就 read {"instance_id":"ID"}。缺编号或可能已有工作时，先 read {}，根据 instances 的 summary 和 completed 找到委托，核对实参和最近成果。多项仍同样匹配时向用户确认。已封存的实例可以查阅交付内容。
- 新委托用 start {} 看启动条件。若需分工，先确定共享范围，启动实参会对所有可读成员可见。收到编译提示时交给[编译 Skill](skills/actrell-compile/SKILL.md)，准备完成后回到原委托。按 inputs 规格传入实际值创建实例，open=true 时可自由组织，空输入也传 {"inputs":{}}。
- 如果目标是设计可复用的工作方法，转到[设计 Skill](skills/actrell-design/SKILL.md)。

## 选择下一步

结合目标、规则、当前成果和缺口，判断下一项能改变结果的工作。把用户明确要求和自行提出的验证设想分开。检验一个未知量取不同值时答案是否改变，再决定它是否值得阻塞交付。材料不足时可以先查证或做小实验。多个方向可独立推进、需要独立复核时，按[协作 Skill](skills/actrell-multi-agent/SKILL.md)分工。对于一次就能完成的委托，如果启动回执已有 finish，条件也已满足，直接提交实际成果和必要的验证记录。省去重复登记同一成果和展开无关表单的步骤。

例如修复偶发失败，可以先复跑测试、比较环境和日志。新证据指向另一原因时，检查哪些已有判断需要更新，再验证修复。一次提交可合并同一轮有价值的变化。保存后来接手者需要的结果、依据、适用条件和待解决事项。长成果保存在业务项目，按架构提供的字段引用，核对文件内容和版本。

## 提交与交付

按操作的 purpose、context、guidance 判断，按 fields 填值。选中的操作卡给出 ref 或 context_ref 时，按该引用展开。当前没有的操作先看 gaps 和可用选项。键末 ? 表示可省略，提交时去掉该标记。数组按元素结构填写，enum 选一项，= 后是固定值或默认值。[复杂字段](references/contracts.md)

~~~sh
RUN act --json '{"instance_id":"ID","view_id":"本人作出判断的视图号","request_id":"本次请求的唯一编号","action":"完整操作名","values":{}}'
~~~

每次 act 写入前生成唯一 request_id，保留原请求供重放。每次判断和 finish 都显式传本人所见的 view_id。mode=delta 仅更新变动项，下一次使用新的视图号。信息缺失时重新 read。拒绝后按 field 和 need 修正保留的 values。材料或视图变化时核对新内容，再作决定。[增量与中断恢复](references/recovery.md)

- 用户还在等材料、需要保留实例或持续办理时，用当前架构提供的操作保存阶段成果，说明可用结论、条件和实例号。
- 完成整件委托时，对照原始要求、实际成果与验证结果，核实必要缺口。用 act 提交 finish，values 只填其 fields。check=true 仅预演。completed 和 delivery 是返回字段。收到 completed=true 后确认封存，核对 delivery 和给用户的答复一致。
