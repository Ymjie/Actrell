---
name: actrell-protocol
description: Actrell 共用请求契约。填写 read、start、act，处理视图、任务、重放和封存时使用。
---

# 请求与回执

每次一个命令和一个 JSON 对象。? 标记可省参数。默认字符串，其他类型见签名。

## 命令签名

~~~text
read(instance_id?, view_id?, name?, ref?, query?, version?, against?:object, since?:integer, offset?:integer, limit?:integer)
start(name?, inputs?:object, version?, definition_id?, trial?:boolean, check?:boolean)
act(view_id, action, values?:object, expected_revision?:integer, check?:boolean, full?:boolean)
~~~

## 按意图选请求

替换 `<占位符>`。架构用 name，实例用 instance_id。inputs、values 按表单填实际值，空实参传 {}。各行独立。

| 意图 → 返回 | 命令 | JSON 对象 |
| --- | --- | --- |
| 检索架构 → architectures、directory | read | `{"ref":"architectures","query":"<关键词>"}` |
| 查设计入口和项目目录 → detail、refs、directory | read | `{"ref":"authoring"}` |
| 核对文件 → 版本、表单、诊断 | read | `{"name":"<架构名>","ref":"architecture"}` |
| 找委托 → instances、trials | read | `{}` |
| 按架构找正式实例 → instances | read | `{"name":"<架构名>"}` |
| 接手 → 当前视图或交付 | read | `{"instance_id":"<实例号>"}` |
| 展开 → detail 或局部菜单 | read | `{"view_id":"<本人视图号>","ref":"<引用>"}` |
| 发现 → project 或绑定表单 | start | `{}` |
| 点名 → 启动表单 | start | `{"name":"<架构名>"}` |
| 新办 → 实例和初始视图 | start | `{"name":"<架构名>","inputs":{}}` |
| 提交一步 → 新视图或交付 | act | `{"view_id":"<本人视图号>","action":"<菜单键>","values":{"<字段>":"<业务值>"}}` |
| 空表单或领取 | act | `{"view_id":"<本人视图号>","action":"<菜单键>"}` |

start 省 inputs 查表单，显式传 {} 即新建。open=true 允许自定实参。version 锁定架构版本。trial=true 隔离试跑，check=true 预演。生成方法查[设计入口](../actrell-design/SKILL.md)。

## 按回执推进

选择本人当前 actions 的完整键，依据 purpose、criteria、context 判断。fields 尾 ? 表示选填，去掉标记并将 ?? 还原为问号。按原层级填实际值，空表单省去 values。sources 自动取值。[字段说明](../../references/contracts.md)

每步替换菜单。same_fields 列出的键沿用上次同名表单，忘记规格时按 ref 展开。mode=delta 合并 observation 直接子键，删除 removed_observation，收到 gaps 时整体替换。丢失上下文按 instance_id 重新 read。finish 永久封存，待补件时先保存进度。

| 约束 | act.action | values |
| --- | --- | --- |
| 通用记录，value 可为任意 JSON，修改时在 values 加记录的整数 version | record | `{"name":"<记录名>","value":"<值>"}` |
| 封存只填 fields 中的键，含 result 才填 result。全部自动取值时省略 values。成功核对 completed=true 和 delivery | finish | `{}` |
| interrupted 时由原提交者恢复，用恢复菜单的 view_id | retry | `{}` |

## 读取引用

公开手册只传 ref。实例内传 view_id 和 ref，照抄 help_ref 可查对应指引，action/操作名 返回单操作视图。普通 detail 沿用原视图。常用引用有 inputs、records、events、gaps、observation 和 delivery_sources。分页按 next_offset 续查。

## 署名与任务

先领取再办理。按 targets 核对对象，waiting 查持有人，blocked 查限制。转交或释放用 handoff_ref。[交接步骤](../../references/participation.md)

## 检查与演化

| 意图 → 返回 | 命令 | JSON 对象 |
| --- | --- | --- |
| 查看完整定义 → definition | read | `{"name":"<架构名>","ref":"definition"}` |
| 历史内容版本 → versions | read | `{"name":"<项目架构名>","ref":"versions"}` |
| 对比左到右 → differences | read | `{"name":"<原架构>","ref":"diff","against":{"name":"<新架构>"}}` |
| 按版本汇总 → versions | read | `{"name":"<架构名>","ref":"usage"}` |
| 检验旧实例 → status | read | `{"instance_id":"<实例号>","ref":"replay","against":{"name":"<目标架构>"}}` |

[版本与回放](../../references/cli.md#查询与回放)

## 异常分支

accepted=false 时看 owner、rule_id、field 和 hint。按 need 补正，核对 latest 再提交。act 结果未知时原样重放，start 断线先查清单。[恢复与重试](../../references/recovery.md)
