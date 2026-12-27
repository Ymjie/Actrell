# 接续与错误恢复

## 认出原委托

用 read {} 查看项目 instances 和个人 trials。每一项有 instance_id、revision、summary 和 completed。摘要取启动实参的前 100 个字符，缺少内容时取架构目标。摘要相似时读取对应实例，核对 inputs、最近成果和事件。试跑和正式办理分别接续。

用 read {"instance_id":"ID"} 读取当前状态。ref 可填 inputs、records、record/名称、events、action/操作名、gaps、observation 和回执给出的引用。查原文或定义用 original 或 definition。since 填已知修订号，offset 从 0 开始，limit 为 1 到 200，按 next_offset 翻页。flow 事件含 from、to、values。已封存时读取 delivery，细节可用 ref 查询。

## 切换入口或连接中断

按[运行 Skill](../SKILL.md#选择入口)选择当前可用入口。核对项目、ACTRELL_HOME、架构依赖与实例号。可用 RUN --project 目录 config 检查 project 和 home。收到业务拒绝时按下表处理，即使宿主将工具结果标成错误也要读取回执。

- read 或 start {} 取表单时断线，可以重新读取。
- start 带 inputs 创建时断线，先 read {}，按摘要和实参核实是否已创建。start 没有 request_id。原请求结束且确定尚未创建时才重交，仍有歧义时向用户确认。
- act 写入前生成唯一 request_id 并保存完整参数。回执丢失时用同一编号和原参数重放。静态工具改走通用 act 时补齐原实例号及完整操作名。reused=true 表示取回了历史结果。缺少原编号时，先查当前状态与 events 核实是否已提交。
- 切换后用 read 取得当前视图，核对实际结果和待办，再用本人所见的 view_id 继续判断或封存。

## 合并视图

- 每人依据自己的视图提交。判断和 finish 须传 view_id。封存前核实最近修订和业务条件。单操作展开的视图只覆盖该操作。需要全局修订相等时还可以传 expected_revision。
- 每次正常推进都用当前 actions 整体替换操作菜单。mode=delta 时按直接子键更新 observation，按 removed_observation 移除旧键。removed_actions 也标出退出菜单的操作。gaps 有变化时整体替换。保留未变部分，记住最新 revision 与 view_id。
- observation_ref 表示完整内容按需读取，用其值作 read 的 ref。内联与引用切换时整份替换视图。有效完整视图可跨阶段接收增量。指定 full=true、完整 read、基线缺失或仅有局部视图时返回完整视图。署名时以本人 credential 取新视图，tasks、blocked、source 随每次菜单整体更新。
- 每个实例缓存最近 64 个不同视图。普通操作可以省略 view_id，携带的视图被淘汰时返回完整视图。判断依据过期时核对新版，独立对象可以分别推进。

## 先判断写入是否生效

| 看到的情况 | 处理方法 |
| --- | --- |
| accepted=false，字段错误 | 沿 field 定位。工具参数错误修正外层对象，业务表单沿用返回的 values，按 need 补齐。数组数字键是下标。 |
| reference.ambiguous | 比对 candidates 与原意，用确定的短引用替换歧义名称。 |
| intelligence.stale、reference.stale、revision.conflict | 核对 changes、current、latest 和相关材料后重新判断。缺少 latest 时 read。 |
| finish.incomplete | 逐项核实 gaps，过长时按 ref=gaps 查当前阻塞项，再核对交付字段。 |
| identity.view、identity.required | 按[署名契约](participation.md)取得本人凭据，重新 read。受信复核检查主体和来源修订。 |
| claim.stale、claim.required | 核对任务及领取批次，转交后由接手者重新领取。原请求重放使用原提交者身份及原参数。 |
| observation_error | 操作已提交，重新读取当前状态。 |
| interrupted | 用 act {"instance_id":"ID","action":"retry","values":{}} 恢复原请求。署名请求须另传原提交者 credential。持续失败时保留数据并检查架构依赖。 |

latest 是拒绝时同一事务内的视图，核对后使用其中的 view_id。changes.recent 最多列最近三次变化的简项。需要完整内容时按 changes.ref 和 since 读取。视图过大、依据已淘汰或预演时可能只提供诊断。

例如两人同时改同一笔记录，后提交者先核对新版。若内容已经一致就沿用现状，仍有差异时核对来源再决定如何改写。预演用 check=true，would_complete 表示预计结果，正式封存以 completed=true 为准。
