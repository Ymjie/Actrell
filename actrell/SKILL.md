---
name: actrell
description: 用户指定 Actrell、要求按架构开展工作、接续实例或编译与评估组织架构时使用。
---

# Actrell

**压缩后直接 RUN context ID。** 宿主先将长材料、草稿、正文写到项目文件，按段读取。只交版本化相对路径（如 artifacts/稿-v1.md）和必要短字段。单串≤1024，业务对象≤4096 字符，勿拆存。交付前核对文件。

常规任务直接用下方入口，缺字段才按 ref 查。

RUN 为同目录 run，在项目根目录复用路径。优先用 actrell_ 同名工具传 JSON。ID 为 instance_id。NAME 如 user/team 整体传给 name。

## 入口

- 续办 `RUN context ID`，用 resume.claim 接续，读交接加 --memory M（memory_id）。多份在途从 resume_choices 选 W 查详情。缺 ID 才查 instances 或 trials。
- 新委托首步只用 `RUN architectures NAME` 取得 original 和启动要求。外部 Python 按 authorization 征得明确授权。已有 definition_id 就 `RUN activate NAME '输入JSON'`（inputs），回执已是 context，直接填 forms。
- 缺定义时直接内联编译，跳过 compile、extraction。basis 用原文连续子串数组。roles 按名称映射到含 duties 的对象。定义 inputs 写字段规格。用 `RUN activate NAME '输入JSON' --definition '定义JSON' --version 版本 --check`，成功后原参数去掉 --check 启动并登记首版。

## 从回执执行

1. 结合目标、规则、gaps 与 blockers 自主分工。用 `RUN propose ID '提议JSON'`，按 forms 中 template 填 proposal。正式变更的 by 在对象内，使用实际授权人，更新带 version。

~~~json
{"role":{"name":"撰稿人","duties":"编写文稿","participants":["小林"],"by":"负责人"}}
~~~

~~~json
{"kind":"草稿","objective":"写出文稿","role":"撰稿人","submission":{"文件":{"type":"string"}},"review":true}
~~~

2. 工作顶层直接写 kind，省略 work 外壳和 by。开放组织可自定类型，submission 只声明新增字段，bindings 自动填写。requirements、acceptance、depends_on 和 materials 分别填要求、验收、依赖 W 编号和材料 R 编号的数组。独立复核设 review=true，无需另设角色。reviewer 仅填已有角色名。
3. 排队后 `RUN advance ID`。按 claimable 选人，`RUN claim ID --work W1 --by 参与者`（work_id、by）。取得 works 中完整 claim 后才可交接。`RUN memory ID --content '进度和路径'` 保存后交接 ID 和 memory_id。
4. 按冻结模板和要求 `RUN submit ID CLAIM '提交JSON'`。CLI 直接填字段对象，原生工具放入 values。受阻用 `RUN submit ID CLAIM --control block --reason '原因'`，解决后 `RUN submit ID CLAIM --control resume`。按 outcome、next 继续。由另一人核对复核目标，提交 approved 与 reason。
5. 目标满足且 submit 已给 forms.delivery 就直接 propose，如 `{"delivery":{"by":"负责人","results":["R1"],"rationale":"依据"}}`。仅正式 advance 的 completed=true 表示完成，预演看 would_complete。delivered_results 即封存读回，核对后反馈结果和实例号。

## 补查和恢复

- 同会话同实例同编号同版本全文可复用。仅缺全文、换版或要求封存后重读缺项才查，如 `RUN context ID --ref R1`。truncated 指向 ref 或 refs，分页按 next_offset 继续。
- 按 code、field、hint、template 修正。丢失响应时用原参数和同一 --request-id 重放，reused 属于历史修订。复杂 JSON 用 - 从标准输入读。
- 架构开发见 references/contracts.md。
