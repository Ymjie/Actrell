---
name: actrell
description: 用户指定 Actrell、要求按架构开展工作、接续实例或编译与评估组织架构时使用。
---

# Actrell

日常任务只需本页和回执。读完直接执行对应入口。按模板直接操作，缺具体资料才查。

RUN 代表本页同目录的 run，在项目根目录复用其路径。宿主有 actrell_ 同名原生工具时优先调用，传 JSON 对象。ID 为 instance_id，NAME 为架构 name。

## 入口

- 续办直接 `RUN context ID`，交接用 --memory M（memory_id）和 resume 的有效 claim。多份在途从 resume_choices 选 W 查详情。缺 ID 才查 instances 或 trials。
- 新委托直接 `RUN architectures NAME` 取得 original 和启动要求。外部 Python 按 authorization 征得明确授权。已有 definition_id 就 `RUN activate NAME '输入JSON'`（inputs），回执已是 context，直接填 forms。
- 缺定义时按模板及 capabilities 提取。basis 用原文连续子串数组。roles 按名称映射到含 duties 的对象。定义 inputs 写字段规格。用 `RUN activate NAME '输入JSON' --definition '定义JSON' --version 版本 --check`，成功后原参数去掉 --check 启动并登记首版。仅管理候选用 compile、definitions。

## 从回执执行

1. 结合目标、规则、gaps 与 blockers 自主分工。用 `RUN propose ID '提议JSON'`，按 forms.template 填 proposal。正式变更的 by 在对象内，使用实际授权人，更新带 version。

~~~json
{"role":{"name":"撰稿人","duties":"编写文稿","participants":["小林"],"by":"负责人"}}
~~~

~~~json
{"kind":"草稿","objective":"写出文稿","role":"撰稿人","submission":{"正文":{"type":"string"}},"review":true}
~~~

2. 工作顶层直接写 kind，省略 work 外壳和 by。开放组织可自定类型，submission 只声明新增字段，bindings 自动填写。requirements、acceptance、depends_on 和 materials 分别填要求、验收、依赖 W 编号和材料 R 编号的数组。独立复核设 review=true，指定 reviewer 时填已有角色名。
3. 排队后 `RUN advance ID`。按 claimable 选人，`RUN claim ID --work W1 --by 参与者`（work_id、by）。取得 works 中完整 claim 才算已领。先领再交接，`RUN memory ID --content '交接说明'` 保存后交接 ID 和 memory_id。
4. 按冻结 template、submission_schema 及验收要求 `RUN submit ID CLAIM '提交JSON'`。CLI 直接填字段对象，原生工具放入 values。受阻用 `RUN submit ID CLAIM --control block --reason '原因'`，解决后 `RUN submit ID CLAIM --control resume`。按 outcome、next 继续。由另一人核对复核目标，提交 approved 与 reason。
5. 按 forms.delivery 选择已采纳的业务成果，如 `{"delivery":{"by":"负责人","results":["R1"],"rationale":"依据"}}`。仅正式 advance 的 completed=true 表示完成，预演看 would_complete。逐项核对 deliverables 后反馈结果和实例号，封存后只读。

## 补查和恢复

- 同会话同实例同编号同版本的成果全文可复用，含 material_results 和 delivered_results。缺全文、换版或明确要求封存后读回才补查，如 `RUN context ID --ref R1`。truncated 指向 ref 或 refs，分页按 next_offset 继续。
- 按 code、field、hint、template 修正。丢失响应时用原参数和同一 --request-id 重放，reused 属于历史修订。复杂 JSON 用 - 从标准输入读。命令格式查子命令 --help。
- 特殊需求按章节查 references 下的手册，如 contracts.md 数据字段、compilation.md 比较与选择。
