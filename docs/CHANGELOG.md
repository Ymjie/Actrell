# 变更记录

## 5.0.0

- 宿主通过统一的工作协议提议、领取、提交和推进，正式推进确认后永久封存。支持动态嵌套契约、独立复核和可引用成果。
- 业务状态与工作、成果、独立记忆分区持久化。File 使用格式 2，SQLite 使用 ACT2。旧项目定义需要按新协议开发。
- 原五个架构升级为 2.0，新增 research-brief 1.0。随包提供动态工作、组合、接续与综合验收示例。

## 5.0 前的仓库变更

- 项目统一命名为 Actrell。Skill 入口为 `$actrell`，Python 包为 `actrell`，项目架构放在 `actrell_architectures/`。配置和默认存储使用 `.actrell/`，SQLite 数据库使用 `ACT1` 标识。
- 随 Skill 提供[开发索引](../actrell/references/capabilities.md)、内核与组合契约、模块说明、项目测试模板和完整示例。从 Python 声明生成接口页并运行文档中的代码。
- 内置架构移入 `actrell.architectures.builtins`，新标识为 `quorum-vote`、`goal-acceptance`、`task-submission-review`、`shared-workboard`、`independent-analysis`，版本均为 1.0。
- `actrell/` 现在是可直接归档的 Skill 目录，包含运行代码和 Agent 按需阅读的指引。仓库入口移到根目录 `README.md`。源码检出的 CLI 入口是 `./actrell/run`。
- 内置架构共享的验收、复核和事项动作适配代码位于 `architectures/builtins/support/`。
- `solo`、`delegated-work`、`shared-work` 升至 2.0。工作流按转换表执行，成果、依据、事实、提交和复核按对象保留修订。复核绑定单次提交或单条依据。
- `vote` 2.0 使用开放收集和替换规则。`independent-consensus` 3.0 每轮按固定名单收件，以转换表处理分歧、结束和违规重开。
- 新增三个显式接收局部 JSON 状态的 Python 原子，`atoms 名称` 从实际函数生成签名，并提供状态契约、约束和可执行示例。
- 新增 `atoms [名称]` 和 `architectures 名称 --dev`。Skill 可按需读取编写指南，组合、扩展或从零开发并验证项目架构。
- 删除旧 `voting` 和 `facts` 模块。旧项目需重新绑定完整架构或改用新原子，旧实例由匹配版本的定义接续。
- 新增 `Composition` 与 `Part`，完整定义可按版本复用、裁剪、增加条件、在同一事务中组合并继续派生。
- 内置架构按配置导入，支持移除整个内置架构目录。具体启动示例、成员访问和协作策略由架构提供。
- [independent-consensus](reference/builtins.md) 由主 Agent 直接读取两份独立任务，逐份提交结论和依据，收齐后统一公开。可选记录真实会话标识。按分歧转入受控讨论和开放交流，报告通信违规后作废受影响的结果并重开。
- 三个协作架构通过 `context` 和 `describe` 提供当前指引与参数示例。委派与共享工作分别提供 `assignment` 和 `review_brief`，按进度开放采纳和验收。
- 委派工作显示待覆盖的验收条件，委派与共享工作显示待交付的预期成果。纯文字任务可直接登记结论与依据。
- 通用 Skill 支持主 Agent 按架构说明自主分工、分发材料和接续实例。架构作者可通过 [协作指引](reference/architecture.md) 描述工作方式。
- 移除架构信任名单、`trust` 和 `untrust` 命令，以及协作宿主接口与能力声明。已有实例仍需使用创建时的架构版本打开。
- 新增 `.actrell/config.json`、`Runtime(config=...)` 和 `config` 命令，支持选择内置架构和设置启动默认值。`architectures.modules` 中的项目模块在首次发现或使用架构时自动注册。
- 通过项目配置选择 File 或 SQLite 存储、数据路径和锁等待时间。SQLite 使用 WAL、独立回执表和项目级事务，支持原生 Windows 的 Python 入口。
- 公开 `Storage` 和 `Transaction` 协议，支持向 Runtime 注入存储对象。POSIX 文件锁和原子替换由文件后端管理。

## 4.0.0

- Python 入口改为 `Runtime`、`Instance`、`ExecutionOptions`、`action` 和 `collect`。架构的 Python 签名和说明直接生成可发现的接口契约。
- 实例格式从 1 开始，新实例写入 `.actrell/instances/`。
- 运行时按实例处理并发、预演、修订校验和请求重放。业务生命周期、验收和参与者字段由架构自行定义。
- 重写 `vote`、`solo`、`delegated-work`、`shared-work`。任务和工作板可以按需记名，成果采用版本化引用，调用者负责实际文件处理。
- 移除旧工作项 API、CLI 和 Codex 宿主集成。新的 [通用 Skill](../actrell/SKILL.md) 自带 `run` 命令，自动启动 Runtime，支持架构发现、实例创建与接续、动作执行及自定义模块注册。详见[使用指南](../README.md#快速开始)。
- Skill 支持 Python 3.10 及以上版本。`run` 优先选择本机解释器，缺少时尝试通过 `uv` 获取。可将[精简包](../README.md#安装-skill)安装到用户级 Skill 目录，供多个项目共用。
