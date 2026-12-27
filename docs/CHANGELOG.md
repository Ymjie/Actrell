# 未发布

- 宿主按需使用架构，沿用原有推理与工具。通用 Skill 区分提交前的独立核对和提交后的回读。新增双语首页、黑箱实验及文档导航。[独立安装与全生命周期验收](acceptance/ACTRELL_95_LAYOUT.md)

- Python 架构扩展统一从 `actrell.extensions` 导入 `Context` 和 `Reference`，从 `actrell.extensions.sqlite` 导入 `Database` 和 `page`。已移除原导入路径。使用这些接口的架构包需修改导入并重新编译、授权和审核。随包双图黑板已重新试跑并发布。[扩展接口](../actrell/references/authoring.md#可选-python-接口)

# Actrell 9.5.0

- 将架构判断条件放入 criteria。首次视图提供完整表单和判断依据，连续办理时用 same_fields 复用已知的大表单。[运行协议](../actrell/skills/actrell-protocol/SKILL.md)
- 引入独立的[架构指引](../actrell/references/guidance.md)，支持阶段、操作、字段、错误码和业务信号。拒绝提供规则归属与帮助引用，修正后仍遇到同一问题时追加局部示例。实例固定创建时的指引版本。
- DEFINITION.json 只存行为定义和版本标识。--checklist 维护独立底稿，reviews 保存审核与试跑历史。发布和选版核验架构版本与定义号。[编译与核对](../actrell/references/compilation.md)
- 项目、试跑、授权和候选使用 9.5 独立分区。随包黑板及两个测试架构均以新契约重编并试跑。[独立安装与宿主验收](acceptance/ACTRELL_95.md)

# Actrell 9.4.0

- 统一 CLI、MCP 和 Python 的 [read、start、act](../actrell/skills/actrell-protocol/SKILL.md)。执行者提交本人所见的 view_id、操作名和业务值。空表单可省 values，原值交付显式展示空表单。
- 每份视图独立签发，绑定实例、参与者、操作、表单、依据和领取批次。一次成功后可按原请求取回结果，视图淘汰后仍能重放。预演和拒绝保留正式提交机会。[恢复说明](../actrell/references/recovery.md)
- 接入端按 profile 自动办理本地署名。受信身份核验签发方和主体。独占工作从菜单领取，多个对象按业务名选择，通过 handoff 转交或释放。历史事件保留原操作和证明引用。[参与者与任务](../actrell/references/participation.md)
- 将声明模板与字段规格归入[设计 Skill](../actrell/skills/actrell-design/SKILL.md)。普通推进返回完整操作菜单和业务增量，冲突时提供受影响对象和可用新视图。
- 运行与编译契约升级为 9.4，项目存储使用 .actrell/v9.4/。已重编双图黑板、投票和调研测试架构。旧实例用原版本办理。[独立安装与宿主验收](acceptance/ACTRELL_94.md)

# Actrell 9.3.0

- 所有架构生成入口共用[完整设计说明](../actrell/skills/actrell-design/SKILL.md)。CLI、Python 和 MCP 可用 read 的 ref=authoring 获取同一份正文、可运行示例和项目目录。
- [智能行为](../actrell/references/authoring.md#智能行为)按操作合并声明和动态字段。双图黑板的判断问题和原则写入 DEFINITION.json，Python 可单独补充材料或引用设置。调研简报用纯 JSON 声明交付前的判断问题。
- 宿主直接编写[项目架构文件](../actrell/references/cli.md#项目架构)，通用接口收敛为 read、start、act。删除 define 及 start 的 definition 和 model 参数。项目数据使用 .actrell/v9.3，运行与编译契约统一为 9.3。
- 新增来源路径、可选字段和署名依赖诊断。项目架构可以检索、查看历史及比较版本，支持从独立候选按目标版本替换文件。
- [使用事实和兼容回放](../actrell/references/cli.md#查询与回放)按需分析真实实例，返回历史路径的首次差异和证据缺口。
- [反推材料](../actrell/references/compilation.md#从执行材料还原原文)将可执行声明与 Python 源码交给独立核对者。双图黑板使用新的[私有 SQLite 助手](../actrell/references/authoring.md#私有-sqlite)。[独立安装、盲反推与宿主验收](acceptance/ACTRELL_93.md)

# Actrell 9.2.0

- [define](../actrell/references/cli.md) 单独保存和修订项目工作方法，read 可按架构名查实例。流程诊断列出无法到达交付阶段的分支。
- [交付字段](../actrell/references/contracts.md) 可引用启动实参及最近一次成功提交的原值。有效完整视图可跨阶段增量接续。
- [参与者契约](../actrell/references/participation.md) 支持本地署名、受信主体、独占领取、交接和动态任务。受信签名按需安装 cryptography。CLI、Python、MCP 共享四个通用入口。
- [宿主 Skill](../actrell/SKILL.md)按委托选择方法与入口。[CLI](../actrell/skills/actrell-cli/SKILL.md) 和 [MCP](../actrell/skills/actrell-mcp/SKILL.md) 共用[协议 Skill](../actrell/skills/actrell-protocol/SKILL.md)中的标识作用域、命令签名、请求模板、字段规格和恢复规则。文档校验工具对照运行契约检查签名、占位符模板和章节引用。
- 兼容 9.0、9.1 的项目布局和工作快照。使用新署名或交付来源的实例采用 9.2 运行契约。[独立安装与宿主验收](acceptance/ACTRELL_92.md)

# Actrell 9.1.0

- [通用 Skill](../actrell/SKILL.md)引导宿主按任务决定使用、生成或复用架构。可以用唯一短名或库名/名称点名方法，用实例号接续具体委托。重名时返回候选供核对。
- 未绑定项目的 start {} 返回生成契约。传 project/名称、definition、inputs 一次保存并启动。普通声明随项目保存，按内容版本修订。外部程序沿用授权、试跑和核对。[命令与复用](../actrell/references/cli.md)
- 未封存的正常提交回执保留当前操作菜单，业务观察按变化投影。冲突可返回最近三次变化的简项和同一事务内的最新视图。[接续与拒绝处理](../actrell/references/recovery.md)
- 沿用 9.0 持久化格式。空项目使用参考架构需显式指定 builtin/blackboard。project 为保留库名，已使用该名称的自定义库需换名并更新绑定。[独立安装与真实宿主验收](acceptance/ACTRELL_91.md)

# Actrell 9.0.0

- [跨宿主接入](../actrell/references/tools.md)支持任意安装目录。MCP 工具说明展示固定项目，SDK 缺失或不兼容时报告 mcp.sdk_unavailable。通用 Skill 指导宿主选择 CLI、Python 或现成工具，按原请求恢复写入。[Codex 与 Claude Code 接力实测](acceptance/ACTRELL_9.md#跨宿主接续与可选-mcp)
- [运行与接续](../actrell/SKILL.md)从委托、成果和待核事项选择下一步。五份 Skill 增加方法选择、反例、改道和交接。实例清单提供摘要、修订与完成状态，操作卡按需展开，拒绝回执给出缺口和可沿用的字段。
- [共享黑板](../actrell/architectures/blackboard/ARCHITECTURE.md)支持直接交付、作品引用、单条依据推导和沿用已核实结论。跟踪显式依赖和实际引用，区分用户要求、自主方向与质疑复核，允许说明理由撤销自主追加的必要性。
- [协作](../actrell/skills/actrell-multi-agent/SKILL.md)支持成员回传和共享直写。CLI、Python、MCP 2.x 的判断与封存均由调用者传入本人所见的 view_id。普通操作遇到视图淘汰返回全量，局部判断核对相关依据，封存核对当前修订和交付条件。修复动态判断残留与内联、引用互换产生的错误差异。
- 采用 9.0 契约、项目 .actrell/v9 和独立的定义、试跑与授权目录。使用全新安装目录，旧数据由对应版本查阅。随包架构及两份测试架构已重新编译、试跑、核对和导出。[独立安装与宿主验收](acceptance/ACTRELL_9.md)

# Actrell 8.2

- [运行接口](../actrell/references/tools.md)将每项操作的字段、问题和判断原则合入 actions 下的同一项。读取字段的脚本改用 actions[操作名].fields，提交时在顶层带 view_id。拒绝回执用 values 和 need。连续成功回执可返回 mode=delta，需要全量时用 full=true 或重新读取。
- MCP 按连接和实例托管视图。默认提供三个通用工具。单实例声明式流程可用 `RUN mcp --instance ID` 展开字段稳定的业务工具。
- [业务契约](../actrell/references/authoring.md)支持组合提交和局部版本引用。宿主使用业务名称或短引用。精确编辑通过独立的 maintain 入口复用校验、事务和审计。旧实例按快照执行。
- [共享黑板](../actrell/architectures/blackboard/ARCHITECTURE.md)由模型判断调查方向和价值，程序计算依赖与影响。初答、核实条件与状态分开保存，阶段成果可接续，依据修订后标记重新核实。
- [编译核对](../actrell/references/compilation.md)记录公开能力、内部封装、状态、自由度、交互独立性和成本。试跑区分业务操作与维护写入。[独立安装与宿主验收](acceptance/ACTRELL_82.md)

# Actrell 8.1

- [五个 Skill](getting-started.md#在多个项目间共用安装)分别负责设计、开发具体架构、编译、运行与协作。智能行为通过 focus 提供业务问题、上下文和判断原则。宿主在请求之间推理，提交时由操作底稿核对材料版本。
- [反推与核对](../actrell/references/compilation.md)覆盖声明、模型判断和程序试跑。正式选版、创建新实例和导出需要当前候选通过核对。8.0 实例按原始快照接续，旧候选可补核。
- [双图黑板](../actrell/architectures/blackboard/ARCHITECTURE.md)提供业务操作，支持分支调度、依赖和优先级，区分直接证据与多步推导，修订后重开受影响的回答。
- 架构以业务语言定义判断依据、操作与约束。Actrell 生成宿主指令、表单和按需查询入口。[独立安装与宿主验收](acceptance/ACTRELL_81.md)

# Actrell 8.0

- 宿主从原文按需生成声明与 Python 扩展。可选 flow 强制操作顺序、表单、分支、循环和封存条件。compile --check 在执行外部代码前检查定义和 Python 语法。[编译手册](../actrell/references/compilation.md)
- 架构决定实例何时结束。业务操作可多次交付，read 按 events 查回阶段成果，finish 确认最终封存。[接续与恢复](../actrell/references/recovery.md)
- 移除 Team 专属定义、操作、上下文和引用类型。分工、依赖与复核由架构实现。随包架构仅保留黑板双图。
- 运行入口 start、read、act 统一使用 --json。契约 8.0，File 80、SQLite AC80，默认目录 .actrell/v8。请全新安装，从原文重新构建定义。旧数据留在原位置。[验收记录](acceptance/ACTRELL_8.md)

# Actrell 7.1

- 黑板支持自由探索。Planner 自动登记主任务和质疑复核，按图变化更新探索任务。模型可拆分子任务、并行追查或修订假设。交付校验事实关系、跨图依据、判断间的支持关系和黑板核实。修改依据会重新检查交付资格。
- 本地 MCP 根据 SDK 提供的接口注册工具，兼容支持结构化结果的 1.x 与 2.x。
- 宿主可用项目 architecture 设置选择架构，默认使用[通用黑板双图](../actrell/architectures/blackboard/ARCHITECTURE.md)。投票与调研包移至测试目录。已有实例沿用 7.0 快照和存储格式。
- [三入口](../actrell/references/cli.md)统一 JSON 参数，start 空对象取得表单。用 architectures 列出架构。固定值、待填项和可选字段分别由操作底稿、fill 和 optional 提供。旧位置参数可继续使用。
- [Skill](../actrell/SKILL.md)用完整调用示例说明纠错与接续。目录按运行时、架构管理、交互和工具分包。
- [宿主验收](acceptance/ACTRELL_71.md)记录真实材料复核、跨会话推导和提前交付拦截结果。

# Actrell 7.0

- 运行入口统一为 start、read、act。架构提供可观察事实、操作和完成条件，主 Agent 通过 finish 确认交付。
- 原文可直接运行，Python 扩展拥有持久化目录、私有依赖和操作恢复契约。团队能力通过 team 选择。详见[作者指南](../actrell/references/authoring.md)。
- [通用 Skill](../actrell/SKILL.md) 按需加载[多 Agent 指导](../actrell/skills/actrell-multi-agent/SKILL.md)。MCP 提供三个工具。
- 运行契约 7.0，File 70、SQLite AC70。新实例默认保存到 .actrell/v7/instances。旧实例使用 6.6 版本接续，升级时从原文重新编译并核对架构授权。
- [宿主验收](acceptance/ACTRELL_7.md)记录双图共享、多 Agent 调用成本、跨会话接续和业务校验结果。

# Actrell 6.6

- 宿主负责文件与版本。写入、预演、默认值及绑定结果执行[体积限制](../actrell/references/contracts.md)，超限返回 payload.too_large。压缩后 context 直接恢复唯一在途工作。

- [纯 CLI 指南](../actrell/references/cli.md)和子命令帮助提供直接可用的参数示例，JSON 拒绝标出行列和修正入口。
- 业务值、提交、复核和封存按完整对象预算展开。按实例、成果编号和版本复用已读全文，详情见[宿主回执](../actrell/references/tools.md)。
- CLI 和 12 个原生工具共用交互资料，运行契约 6.4，File 64、SQLite AC64。

# Actrell 6.5

- 架构发现整合能力说明，首次执行直接用 activate 内联提取和预演。启动预演返回校验结果和 completion，完整定义可用 compile 预演检查。
- forms 和 claimable 提供当前模板与领取约束。context 携带记忆恢复冻结任务，领取和正式封存按预算展开完整材料和成果。见[宿主工具](../actrell/references/tools.md)。
- 运行契约 6.4，File 64、SQLite AC64。交互资料独立更新。

# Actrell 6.4

- CLI、Python 和本地 MCP 共用结构化精简回执。启动、接续和推进按用途呈现，契约和完整成果按引用读取。原生工具见[宿主手册](../actrell/references/tools.md)。
- 拒绝修正使用当前授权、版本、已校验字段和冻结提交要求。参数解析错误返回 JSON。
- 运行契约 6.4，File 64、SQLite AC64。使用空存储路径和重新编译的定义。两个内置架构已附 6.4 精选版。

# Actrell 6.3

- 用户架构库和命名外部库跨项目共享。将原项目的自定义架构目录移入个人库，或将其父目录登记为外部库。
- 预编译可保留多份不可变候选，比较差异、隔离试跑、固定选择并导出精选定义。两个内置架构均随包提供运行定义。
- 发现阶段只读取文件。外部 Python 按限定名称及内容版本授权，接续时检查快照。
- 运行契约 6.3，存储格式 File 63、SQLite AC63。旧版项目使用原 Git 版本接续，新实例选择空存储路径。

# Actrell 6.2

- 宿主发现、说明、模板、决策摘要和拒绝修正统一归 Interaction。CLI 和 Python 共用同一渲染路径。
- 架构、内核契约、交互层独立版本化。回执保存原始事实，重放时套用当前提示。渲染异常可取回原提交结果。
- 拒绝回执按当前契约生成修正模板，带请求编号的首次提交也能拿到相同模板。改版成果可显式依赖被它直接替换的版本。
- 6.2 采用独立定义目录与新实例格式 File 62、SQLite AC62。旧版数据通过原 Git 版本读取，6.2 项目使用新路径。

# Actrell 6.1

- 开放架构可从目标开始，自主调整角色、工作标准、业务状态、正式决定和资源。
- 独立跟踪必做事项、前置依赖、版本引用和审批。支持多成果交付、返工和候选失效。
- 按需发现操作契约与模板，支持分页读取、提取修订与 6.0 旧实例接续。仅正式 advance 可以封存。

# Actrell 6.0

- 每个架构以 ARCHITECTURE.md 为入口。可选单文件或 Python 包增加九种约束与验收检查。
- 宿主按统一提取契约登记运行定义。实例保存原文、角色和约束快照，支持版本隔离与跨会话接续。
- 动态角色、字段合并、滚动领取、当前成果引用与独立复核进入通用运行时。正式 advance 独占完成确认。
- 发布两个内置架构。移除 Python 动作注册、组合、原子及旧配置。File 6 与 SQLite ACT6 使用新格式。旧版代码、文档和测试在 Git 基线 c3bbb18。
