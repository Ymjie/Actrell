---
name: actrell
description: 当用户要求使用 Actrell、开发或指定 Actrell 架构、调用 $actrell，或查看、操作、接续已有实例时，通过统一工作协议处理。
---

# 使用 Actrell 5

在工作项目根目录运行本文件同目录的 `run`，下文用 `RUN` 表示其实际路径。其他目录使用 `RUN --project 项目根目录 子命令`。需要 Python 3.10+，原生 Windows 用 `py -3 -X utf8 路径/actrell/__main__.py`。使用 CLI 的 JSON 回执操作实例。架构规定业务限制和调度，宿主负责规划、实际执行、语义判断与交付。

## 开始或接续

- 新任务用 `RUN architectures` 发现架构，优先用户指定的架构。`RUN architectures 名称` 返回启动字段 `inputs`、模板和指引。`RUN activate 名称 'JSON对象'` 创建实例。保存 `instance_id`，下文记为 `ID`。收到 `context_error` 也已创建，可用该 ID 接续。
- 接续用 `RUN context ID`。可用 `RUN instances` 找回 ID。拿到记忆标识时加 `--memory 标识`。按用户目标核对当前事实。`active` 中已领工作的 `work_id` 可以通过 `RUN context ID --ref 工作ID` 取回领取凭据。接管前核对原执行者的进度。

## 运行循环

1. 创建、接续、提议或提交后运行 `RUN advance ID`。**只有正式 advance 返回 completed=true 才能报告整个实例完成**。核对 `result` 与实际交付物，向用户提供成果和实例 ID。预演、提交成功、工作队列空都需要继续确认。
2. 读 `instructions`、业务 `context`、`progress`、`active`、`recent`、`available`。用 `RUN context ID --ref 引用` 展开工作、成果或 `references` 中的业务资料。历史决定有疑问时先查确切成果。
3. 自主判断需要哪些新工作。`proposal` 存在时可 `RUN propose ID 'JSON对象'`，可连续提出多份再推进。按 `proposal.kinds` 选择 `kind`，仅一种可省。写具体 `objective`，业务输入填在 `inputs` 内。`materials` 填当前实例的有效引用列表，`requirements`、`acceptance` 填要求与验收标准的字符串列表。需要另一位实际参与者复核时传 `review:true`。
4. 有就绪工作时用 `RUN claim ID`，默认领取全部，按需加 `--limit 数量` 或 `--work 工作ID`。逐份读取 `works` 的目标、材料、`details`、限制和 `forms`。可以自己做或使用宿主工具分派。遵守独立执行和信息传递限制，仅转交获准的单份内容。
5. 按表单和真实工作结果运行 `RUN submit ID 领取凭据 'JSON对象'`。凭据取 `claim`，每次领取都重新核对 forms，多个表单必须加 `--form 表单名`。需要记名时加 `--by 实际姓名`，要求复核的原件和复核工作均需记名。收到新 `work.claim` 时改用它继续。部分工作返回即可推进并补位。
6. 执行受阻可用 `RUN submit ID 领取凭据 --control block --reason 原因`。解决后用 `--control resume`，交还用 `--control release`。仍有工作执行时等待实际结果。缺少必要条件且无法继续时报告缺口和接续标识。

## 填写契约与记忆

- JSON 按名传值，可把参数位置写成 `-` 从标准输入读取。用真实值替换模板占位符，遵循 `required`、`default`、`enum` 和字段类型，只提交所选表单公开的字段。按错误的 `field` 和 `message` 修正后重试。凭据过期则刷新上下文。
- 提议时按需用 `submission` 增加结果字段。例如 `{"objective":"核对逐年金额","submission":{"rows":{"type":"array","minItems":1,"items":{"type":"object","fields":{"year":{"type":"integer"},"amount":{"type":"number"}}}}}}`。新字段默认必填。保留基础契约，工作领取后如需扩展，引用原工作或成果另提一份。
- 保存交接记忆用 `RUN memory ID --content 'Markdown'`，保留返回的 `memory.memory_id` 和 `version`。用 `RUN memory ID 记忆ID` 读取，加 `--version 当前版本 --content '新内容'` 更新。只将指定记忆移交给接续者。重要决策应在封存前记录。封存后记忆只能读取。工作事实和验收以正式回执为准。
- 实例写入可加 `--check` 预演。对需要重试的操作，从首次正式写入起使用相同 `--request-id` 和参数。依赖特定快照时指定 `--expected-revision`，冲突后重新读取并决定。

## 项目开发

需要开发架构时读[内核契约](references/authoring.md)和[能力索引](references/capabilities.md)，按需读对应模块、[组合说明](references/composition.md)和[综合示例](references/examples/full-stack-release-approval.md)。按[测试与登记](references/testing.md)先在临时项目验证，再将模块放入目标项目 `actrell_architectures/`，合并 `.actrell/config.json` 的 `architectures.modules`。用 `config`、`architectures 名称 --dev` 核对生效配置和开发定义，最后在目标项目创建或接续正式实例。
