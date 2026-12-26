---
name: actrell
description: 用户指定 Actrell、要求按架构开展工作、接续实例或编译与评估组织架构时使用。
---

# Actrell

**读完本页，下一次调用直接取 architectures 或 context。** 常规执行只用本页和回执。按 forms 直接填写，已有模板时跳过契约查询。仅缺具体字段时按 ref 展开。手册用于架构开发，避免浏览目录、通读资料。

宿主先把长材料、草稿、正文写入项目文件，按段读。只交版本化相对路径（如 artifacts/稿-v1.md）和必要短字段。单串≤1024，业务对象≤4096 字符，勿拆存。交付前核对文件。

优先用 actrell_ 同名工具传 JSON。纯 CLI 在项目根目录复用同目录 run 的路径（RUN）。ID 是 instance_id，NAME 如 user/team 原样传给 name。

## 入口

- 压缩后 RUN context ID，交接用 `RUN context ID --memory M`（memory_id），用 resume 中的 claim。多份在途从 resume_choices 选 W。找回 ID 查 instances 或 trials。
- 新委托用 `RUN architectures NAME` 取得 original 和启动要求。外部 Python 按 authorization 征得明确授权。已有 definition_id 直接 `RUN activate NAME '输入JSON'`（inputs），回执已是 context，直接填 forms。
- 缺定义时内联编译。basis 为原文连续子串数组，roles 按名称映射到含 duties 的对象。定义 inputs 写规格，预演也传实际输入。用 `RUN activate NAME '输入JSON' --definition '定义JSON' --version 版本 --check`，成功后原参数去掉 --check 启动并登记首版。

## 从回执执行

1. 按目标、规则和缺口自主分工。用 `RUN propose ID '提议JSON'`，按 forms 中 template 填 proposal。变更的 by 填对象内，更新带 version。已有角色直接用。

~~~json
{"role":{"name":"撰稿人","duties":"编写文稿","participants":["小林"],"by":"负责人"}}
~~~

~~~json
{"kind":"草稿","objective":"写文稿","role":"撰稿人","submission":{"文件":{"type":"string"}},"review":true}
~~~

2. 工作顶层写 kind，省略 work 外壳和 by。开放组织可自定类型。submission 仅声明新增字段。requirements、acceptance、depends_on 和 materials 分别填要求、验收、依赖 W 编号和材料 R 编号的数组。需要独立复核才设 review=true，另一人即可领取。reviewer 限已有角色。
3. 排队后 `RUN advance ID`。按 claimable 选人，`RUN claim ID --work W1 --by 参与者`（work_id、by）。取得 works 中完整 claim 后才可交接。`RUN memory ID --content '进度和路径'` 保存后交接 ID 和 memory_id。
4. 按冻结模板 `RUN submit ID CLAIM '提交JSON'`。CLI 直接填字段对象，原生工具放入 values。受阻用 `RUN submit ID CLAIM --control block --reason '原因'`，解决后 `RUN submit ID CLAIM --control resume`。按 outcome、next 继续。由另一人核对复核目标，提交 approved 与 reason。
5. 目标满足且 submit 已给 forms.delivery 就直接 propose，如 `{"delivery":{"by":"负责人","results":["R1"],"rationale":"依据"}}`。仅正式 advance 的 completed=true 表示完成，预演看 would_complete。delivered_results 就是逐项读回，直接答复。

## 补查和恢复

- 复用同会话同实例同编号同版本全文。缺全文、换版或指定封存后重读缺项才查，如 `RUN context ID --ref R1`。truncated 指向 ref 或 refs，分页按 next_offset 继续。
- 按 code、field、hint、template 修正。丢失响应时用原参数和同一 --request-id 重放，reused 属于历史修订。复杂 JSON 用 - 从标准输入读。
