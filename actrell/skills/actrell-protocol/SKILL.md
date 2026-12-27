---
name: actrell-protocol
description: 填写 Actrell 的 define、start、read、act 参数，生成声明、解析回执、署名领取、修正拒绝或封存时使用。
---

# 请求与回执

## 按意图选请求

每行独立。替换 `<占位符>`，{} 按表单填实值，无字段保留 {}。架构名指方法，实例号指具体委托。

| 意图 | 命令 | JSON 对象 |
| --- | --- | --- |
| 找旧委托，核对 summary、completed | read | `{}` |
| 按架构筛选正式实例 | read | `{"name":"<架构名>"}` |
| 接续原实例 | read | `{"instance_id":"<实例号>"}` |
| 查局部，历史用 events | read | `{"instance_id":"<实例号>","ref":"<引用>"}` |
| 查项目方法或绑定表单 | start | `{}` |
| 点名已有架构取表单 | start | `{"name":"<架构名>"}` |
| 用已有架构办新委托 | start | `{"name":"<架构名>","inputs":{}}` |
| 只存方法 | define | `{"name":"project/<名称>","definition":{"goal":"<目标>"}}` |
| 生成并办理 | start | `{"name":"project/<名称>","definition":{"goal":"<目标>"},"inputs":{}}` |
| 推进或封存 | act | `{"instance_id":"<实例号>","view_id":"<本人视图号>","request_id":"<本次唯一号>","action":"<操作>","values":{}}` |

已有方法用唯一短名或库名/名称，重名看 choices。start 用项目绑定可省 name。按表单填 inputs，open=true 可自定。额外参数都在顶层。

- define、start 锁版或修订加 version。外部包试跑沿用 trial_start 的 name、definition_id、trial，可带 model。
- read 查增量用 since，分页用 offset、limit。act 需全量回执加 full=true，需全局修订一致加 expected_revision。define、start、act 可加 check=true 预演。

## 按回执推进

- 从最新 actions 取完整键作 action。按 purpose、context、guidance 判断，按 fields 填 values。? 标选填，提交去掉后缀。enum 选一，数组按元素规格填。ref、context_ref、sources_ref 原样传 read.ref。
- view_id 只传 act。mode=delta 合并变化，用新菜单和新视图继续。默认 record 填 {"name":"<记录名>","value":"<值>"}，修改加记录的 version。
- 封存选 finish，默认填 {"result":"<成果>"}。核对 sources，只填手工字段。确认 completed=true 和 delivery。
- 拒绝按 field、need、gaps 修正。冲突先核对 changes 和 latest。act 回执丢失用原编号及原参数重放。[接续与恢复](../../references/recovery.md)

## 署名与任务

本地身份用 act 选 @join，values 填 {}。本人保留申请回执的 credential。署名 start、read、act 顶层加 "credential":"<本人凭据引用>"，核对 actor.actor_id。换人用本人身份 read。

- 无 task 直接署名。@claim、@release 的 values 填 {"task_id":"<任务号>"}，取自 tasks。@transfer 再加 "to":"<接手者公开 actor_id>"，接手者重新领取。
- 业务提交时，多项同类在办才需在顶层加 task_id。领取批次跟随本人视图。强制异人复核用 verified 和 different_from。[身份契约](../../references/participation.md)

## 当场生成

项目 definition 只需 goal，省略架构包专用的 basis。以下键按需合并，同名占位符一致。records=false 关闭默认记录。inputs 在定义内写规格，顶层写本次实值。

~~~json
{
  "rules":["<判断原则>"],"records":false,
  "inputs":{"<输入名>":{"type":"<输入类型>"}},
  "flow":{"initial":"<起点>","states":{
    "<起点>":{"actions":{"<操作>":{"to":"<终点>","fields":{"<字段>":{"type":"<字段类型>"}}}}},
    "<终点>":{"can_finish":true}
  }},
  "intelligence":{"<操作>":{"purpose":"<判断问题>"}},
  "participation":[{"actions":["<操作>"],"level":"local","task":"<任务名>"}],
  "finish":{"<交付项甲>":{"from":{"input":"<输入名>"}},"<交付项乙>":{"from":{"action":"<操作>","field":"<字段>"}}}
}
~~~

流程操作只放 to 和可选 fields。分支、返工按操作指向目标状态。flow.no_finish_path 时核对返回路径。类型用 string、integer、number、boolean、array、object 或 null。字段默认必填，下次可能缺的加 "required":false。from 自动取输入或最近一次成功提交的原值。

[类型与嵌套](../../references/contracts.md)
