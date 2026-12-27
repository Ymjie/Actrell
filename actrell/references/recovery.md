# 接续与错误恢复

- 接续用 read {"instance_id":"ID"}，忘记编号用 read {}。ref 可填 inputs、records、record/名称、events、action/操作名、gaps、observation 和回执给出的引用。需要原文或定义时用 original 或 definition。since 填已知修订号，offset 从 0 开始，limit 为 1 到 200，按 next_offset 翻页。
- 持续运行的实例用架构操作提交每次业务成果，按需通过 ref=events 读取历史 result。flow 事件另含 from、to、values。接手后按当前 phase 和 actions 继续，只有结束整个实例才提交 finish。
- 字段拒绝查看 code、field 和 expected。错误发生在工具参数时修正外层对象，发生在启动或操作表单时沿用保留的 values，按 need 补齐缺项。数组修正中的数字键是下标，替换对应位置。业务拒绝按 message、ref、gaps 核实事实。
- 传入所依据回执的 view_id，保留对应的业务版本。缓存按实例保留最近 64 个不同视图。intelligence.stale、reference.stale 时重新 read 后判断。reference.ambiguous 返回同名候选。
- 连续成功的 act 可以返回 mode=delta。actions 与 observation 按直接子键更新，removed_actions、removed_observation 列出移除项。gaps 变化时整体替换。切换阶段、指定 full=true 或完整 read 时取得全量视图。
-需要防止其他写入时，把实例的 revision 作为 expected_revision 传入 act。冲突后重新读取，核实变化并重算。
- act 写入前可指定 request_id。响应丢失时以相同编号、操作和原参数重放。reused=true 对应历史修订，用 read 读取当前状态。observation_error 表示操作已提交，重新读取即可。
- 若 read 返回 interrupted，提交 act {"instance_id":"ID","action":"retry","values":{}}。运行时使用原请求编号和已校验参数恢复。持续报错时保留实例及数据，检查依赖。
- start 的 check 只校验，正式启动才产生实例号。act 的 check 为预演，would_complete 表示预计结果。正式 finish 返回 completed=true 才封存，封存后只读。
