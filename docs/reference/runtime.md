# 运行时接口

[文档首页](../README.md) · [架构 API 6](architecture.md) · [委派与接班](../guides/delegation.md)

## 项目与存储

| 契约 | 当前版本 | 位置 |
| --- | --- | --- |
| 项目配置 | 2 | `.trellis/config.json` |
| 工作项格式 | 6 | `.trellis/work/工作项ID/work.json` |
| 架构 API | 6 | 架构目录的 `architecture.json` |
| 宿主 API | 4 | 适配器的 `TRELLIS_API` |

各版本独立校验。遇到旧格式工作项，读取时报告实际版本和所需版本，保留原文件。`work.json` 指向当前阶段和各实例的私有快照，`work.lock` 保护提交。`entry.json` 保存生成成员入口所需的派生材料，工作项只保存密钥摘要。

格式 6 的顶层字段为 `schema_version`、`id`、`revision`、`status`、`project`、`host`、`current_stage`、`stages`、`requests`、`member_requests`、`extensions`。Python 和 CLI 响应用 `work_id` 返回持久化的 `id`。实例私有状态写入 `snapshots/inst-<标识>/r<修订号>.json`，由 `stages` 中的 `snapshot` 选择已提交版本。[状态定义](../../kernel/state.py) · [快照存储](../../kernel/store.py)

项目可以设置 `architectures`、`default_architecture`、`settings.<架构名>` 和 `hosts.<宿主名>.available`。配置的相对路径以项目根目录为准。项目与宿主共同限定可用能力。创建成员环境时，调用方传入核定后的特性集合。

阶段记录的 `uses` 决定可调用动作和可用字段，`required_uses` 记录用户条件、交付约定和本次移交所需的能力。格式 6 将各能力的状态放入 `extensions` 下各自的命名空间。[能力声明](architecture.md#按阶段选择能力)

主会话可用 `resume` 读取历史回复、发布和采纳记录。当前阶段关闭来源核验时，依赖文件的旧交接显示为 `unverified`。使用 `team --stage s1` 按原阶段能力复查。迟到收件也按委派所属阶段处理。[跨阶段用例](../../tests/test_capabilities.py)

## 微内核与能力注册

`trellis.kernel` 的 `Store(location, load_model, actor)` 默认使用空的 `Registry()`。`create(store, model)` 创建首个阶段，`execute(store, request, ...)` 执行模型声明的动作和阶段切换。空注册表对应 `extensions: {}`。各阶段的 `Driver` 通过 `decide`、`observe` 和 `guidance` 参与求值。[独立运行示例](../../tests/test_kernel.py)

构造 `Registry(*plugins)` 后以 `registry=` 传给 `Store`。每个 `Capability` 声明动作及其 `Field`、模式和 `Access` 条件，注册操作、查询以及初始化、投影和提交复核等钩子。注册表在读取时核对持久化的命名空间。[注册协议](../../kernel/capabilities.py)

`capabilities/assembly/` 将以下五个能力包注册到标准运行时，负责工作项创建、状态加载和请求分派。Python 调用者通过 `trellis.capabilities` 使用运行时，架构驱动从 `trellis.capabilities.contract` 导入公开类型。[标准组合](../../capabilities/assembly/requests.py) · [运行时入口](../../capabilities/runtime.py) · [架构契约](../../capabilities/contract.py)

| `extensions` 命名空间 | 主要状态 |
| --- | --- |
| `delegation` | `outcome`、`constraints`、`assignments`、`replies`、身份记录与决策 |
| `provenance` | `workspace`、`expected`、`artifacts`、`latest` |
| `evidence` | `criteria`、`evidence`、`completion` |
| `delivery` | `delivery_dir`、`deliveries`、已签收批次与版本 |
| `native_sync` | `native` |

## Python 请求接口

调用环境提供项目、架构加载器和宿主身份。`trellis.catalog` 提供基于目录的默认实现。内核通过注入的对象调用这些接口，CLI 负责解析命令和渲染输出。单独安装 `kernel/`、`capabilities/` 和 `catalog/` 即可用自有宿主运行外部架构。[独立进程验证](../../tests/test_runtime.py)

下面使用声明了成员角色的架构，项目目录来自宿主。

```python
from functools import partial
from trellis.catalog import Architecture
from trellis.capabilities import Actor, ExecutionOptions, Request, Runtime

project = host.environment.project
load_model = partial(Architecture, project=project)
runtime = Runtime(project, load_model)
main = Actor(host.environment)
created = runtime.activate(Request("activate", {"outcome": "检查重复订单"}), actor=main)
work = runtime.open(created["work_id"], actor=main)
spec = work.describe("delegate")
request = Request("delegate", {
    "role": spec["roles"][0], "responsibility": "核对订单编号", "question": "哪些订单号重复？",
})
preview = work.execute(request, options=ExecutionOptions(check=True))
options = ExecutionOptions(request_id="orders-1", expected_revision=preview["revision"])
prepared = work.execute(request, options=options)
key = prepared["assignment"]["assignment_id"]
member = Actor(assignment_id=key, member_key=prepared["member_key"])
worker = runtime.open(created["work_id"], actor=member)
work.execute(Request("bind", {"assignment": key, "session_id": actual_session_id}))
task = worker.execute(Request("context"))
```

`runtime.open` 立即核验工作项和凭据。只执行一次请求时可用 `runtime.handle(work_id, actor=main)`，将读取和凭据核验推迟到实际操作。两种句柄都在每次调用时重新读取事实。`Actor` 的 `remaining_slots`、`remaining_depth` 进一步限定宿主余量。

`describe()` 返回当前修订、实例、可用动作及受阻原因。`describe(name)` 返回该动作的参数、默认值、目标和执行选项。`ExecutionOptions(stage="s1")` 可查询历史阶段。

需要先解析扩展参数时，用 `schema = work.extension_schema("note")` 取得 `action`、`params`、`instance_id` 和支持的选项。此查询只读声明，已完成任务中的动作也能按原参数重放。执行 `Request(schema["action"], params)` 时传入 `ExecutionOptions(instance_id=schema["instance_id"])`，确保读取声明后发生阶段切换会报实例冲突。历史查询在两次调用中指定相同的 `stage`。执行器统一核验权限与回执。[扩展回归](../../tests/test_runtime.py)

委派重放返回原来的成员入口。将 `member_key` 仅交给对应成员。成员接单可带 `wait_bound` 秒数或通过 `since` 传入上次完整上下文。收到 `pending` 时等待绑定，收到 `stop` 时按 `reason` 停止。使用真实会话标识完成绑定后再发布或交接。[完整 Python 协作示例](../../tests/test_runtime.py)

### 已注册动作与当前权限

`Runtime.action_schemas()` 返回已注册的公开动作，包含创建、读、写和宿主调用建议。`Runtime.permissions()` 返回可授予角色的动作、操作和授权项。`work.describe()` 再按身份、阶段与当前事实筛选。生成解析器时使用已注册契约，已完成请求可凭原参数重放。[注册表](../../capabilities/assembly/requests.py) · [分层测试](../../tests/test_cli_schema.py)

命令行和扩展共用参数渲染器。字段的类型、默认值、候选值、是否可重复和必填性来自 `Field`。`positional` 指定位置参数，`item_name` 表示单项名称，`multiline` 允许从标准输入读取原文。默认开启的开关可用 `negative_name` 指定关闭时的名称，省略时自动加 `no-` 前缀。动作的 `description`、`options` 与 `batch` 提供帮助和执行选项。[契约](../../kernel/schema.py) · [CLI](../../cli/work_item.py)

### 请求参数

所有基础动作和架构扩展共用字段校验、默认值与执行选项。查询和宿主操作建议按当前状态求值，只有写操作支持预检与请求回执。回复来源由接入层提供。委派只需 `role`、`responsibility` 和 `question`。省略多值参数与显式传入空列表具有相同的委派回执。单份发布直接传 `name`、`path`、`format` 和可选 `sources`。批量登记只传有序非空的 `rows`，执行时指定请求 ID。错误中的 `index` 从零开始。[动作契约](../../capabilities/assembly/requests.py)

- 委派时，`params.outputs.properties` 列出每份预期成果的必填字段 `name`、`path` 和 `format`。`requires` 列出指定成果时还需提供的 `output_dir`。输出路径相对该目录。错误字段按 `outputs[1].path` 这样的路径定位。
- 绑定、撤回和交接时，先填写 `missing` 中的公共参数。若不同委派还需要不同参数，再读取 `missing_by_target[assignment_id]`。例如已绑定的撤回需要 `session_id`，已收件的交接提示选择 `reply_id`。完整 `context` 按动作名组织这两项。
- 发布时有多个候选来源，按 `source_choices` 选择实际使用的版本。即使上级只约定了输出目录，成员也能用 `describe("publish")` 查询候选版本。

### 失败与恢复

所有领域异常继承 `KernelError`。调用者可按类型处理，`action` 指向出错的操作。待绑定、停止和验收缺口分别读取 `pending`、`stop`、`ready` 与 `gaps`。

| 异常 | 如何继续 |
| --- | --- |
| `InvalidRequest` | 根据 `field` 和批次 `index` 修正请求。 |
| `PermissionDenied` | 核对身份、材料范围及宿主能力，重新查询可用动作。 |
| `RevisionConflict` | 比对 `expected_revision` 和 `current_revision`，读取最新事实再作决定。 |
| `RequestConflict` | 按 `request_id` 和 `kind` 核对原动作、参数、文件、实例或切换修订。 |
| `InvalidState` | 按可用的 `stage`、`ref` 或 `status` 检查当前记录。中断后重新打开工作项，沿用原请求 ID 查询提交结果。 |

## 宿主 API 4

`runtime.host_snapshots(environment, work_id)` 提供当前项目和宿主可关联的线程及委派摘要。省略 `work_id` 时遍历本项目。`runtime.host_access(work_id, environment, parent_id=..., member_key=...)` 按直接上级身份提交观察。成员凭据只授权对应身份。

`spawn(request)` 默认接收参数数组形式的 `entry`。适配器可声明 `ENTRY_FORMAT = "text"` 接收已经渲染的完整入口说明。CLI 生成可独立执行的成员命令，宿主按需转换为文本。事件桥从命令中解析关联信息，注入任务时与 CLI 共用动作契约生成的命令示例。[CLI 渲染](../../cli/rendering.py) · [宿主入口](../../hosts/member_entry.py) · [命令示例](../../catalog/commands.py) · [事件桥](../../hosts/codex/bridge.py)

`Host.observe_assignment` 按直接上级权限提交创建观察、绑定和收件。宿主先用 `host:launch` 记录 `assignment`、`parent_thread`、`call_id` 和可选的 `name`，取得结果后再用同一调用补充 `session_id` 和 `thread_id`。`team` 用 `awaiting-creation-receipt` 标识等待结果，用 `awaiting-thread` 标识已有控制路径、等待实际线程，用 `created` 标识已创建待绑定。`bind` 复核记录与身份后开放材料。此观察入口由宿主调用。[调用示例](../../tests/test_host_observations.py)

适配器按需提供 `identity`、`spawn`、`control`、`native_sync`。`FEATURES` 和可用方法决定能力。`execution=proposal` 表示由宿主执行的建议，真实会话操作发生在事务提交之后。已验证的主会话更替需由宿主为 `resume` 提供接管证明。[宿主入口](../../hosts/__init__.py)

以下 Python 片段在项目已加载 `host` 和 `load_model` 后使用。`load_model` 是绑定当前项目的架构加载器。`assignment_id` 和 `member_key` 来自该成员的专用入口。

```python
task = host.member_context(work_id, load_model, assignment_id, member_key)
update = host.member_context(
    work_id, load_model, assignment_id, member_key, brief=True, previous=task
)
```

### 接单信息

| 字段 | 宿主如何使用 |
| --- | --- |
| `pending=bind` | 等待绑定，稍后重新取任务。 |
| `question`、`responsibility`、`constraints` | 说明问题、职责和限制。 |
| `inputs`、`stale_inputs` | 提供获准版本与路径，标明需更新的材料。 |
| `actions`、`blocked`、`missing` | 提供可执行动作、阻塞原因和待填参数。 |
| `instructions`、`guidance` | 呈现角色指南和架构给出的当前步骤、等待或回复要求。 |
| `outputs`、`output_dir` | 声明期望成果和可写范围。目录为空表示只读。 |
| `publication.rows` | 每份待发布成果的 `name`、`path`、`format` 和 `sources`。多文件任务同时提供 `publication.request_id`。 |
| `source_choices` | 让成员按文件确认实际来源。单一来源由运行时填写。 |
| `stop=true` | 关闭当前任务，展示 `reason`。 |

CLI 在这份任务上生成 `publish_commands`。宿主可直接呈现同一组参数。需要比较自行渲染的两份成员任务时，可调用 `trellis.capabilities.context_changes(previous, current, brief=True)`。`capacity` 可提供 `remaining_depth`、`remaining_slots`。成员入口独立读取任务，直接上级保留真实会话标识和委派对应关系。

`previous` 需要同一工作项、操作者、架构实例的上次任务。取增量时保留返回头里的工作项、操作者、阶段、修订与状态，按 `changes` 覆盖同名字段，删除 `removed` 中的字段。简版省略完整角色指南和扩展声明。停止或等待状态直接替换当前任务。比较过程只读，每次重新核对授权、路径和文件有效性。[任务投影](../../capabilities/delegation/tasks.py)

### 收件与确认

```python
receipt = host.receive_reply(
    work_id, load_model, assignment_id, session_id, turn_id, message,
    request_id=request_id,
)
reply_id = receipt["reply"]["reply_id"]
```

`Host.receive_reply` 使用直接上级的权限。上级本身也是成员时，额外提供该上级的 `parent_id` 和 `member_key`。在命令行登记原话用 `receive`。宿主登记的来源为 `host`，手动登记为 `caller_reported`。

运行时核对已绑定的会话。委派、会话和轮次共同确定 `reply_id`。同轮同文复用首次原话和材料范围，后续轮次单独记录。直接上级在 `handoff` 中选择原话和采用的文件版本。文字判断依赖当轮收到时的授权输入，文件交接按明确选中的版本核验来源。[收件实现](../../capabilities/delegation/replies.py)

多级委派的上级和下级都已关闭时，宿主仍可携带原直接上级的凭据，按原阶段权限归档下级已绑定会话的迟到消息。接班者可在 `team --detail` 中按 `late_reply_ids` 追溯。归档只追加原话，保留封存的架构快照和原采纳决定。已关闭的成员入口只返回停止信息。[跨阶段回归](../../tests/test_replies.py)

## 验收与提交

1. CLI 在进入重试循环前解析参数和标准输入。执行器加载工作项、核验身份，按操作者、原实例、动作和规范参数查询请求回执。命中后返回已有结果，新写入复查预期修订和授权。
2. 在内存草稿上计算决定、执行基础动作与受限操作。终验和阶段封存先纳入拟关闭委派。预检的 `changes` 按发生顺序列出草稿变化，包含 `ready=false` 时已拟关闭的委派。预检后丢弃草稿，原修订和各委派状态保持有效。
3. `exit` 核查阶段义务、移交版本及在途事项。`delivery` 核查本次签收范围。`finish` 汇总全局条件、必交名称、版本证据和签收内容。架构补充的依据仅参与验收。省略 `evidence` 时使用适用的有效证据，显式空数组选择零条。无关异常进入诊断。
4. `observe` 生成实例私有状态。切换阶段同时处理旧实例的 `sealed` 和新实例的 `activated`。加锁复查修订及已读取文件的身份，写入实例快照，原子替换 `work.json`。并发冲突重新加载求值，显式旧修订报错。
5. 文件签收分预留、复制、独占发布和签收。复制使用交付锁，发布前复查文件，签收回读目录和内容。`resume` 对账未完成操作。完成回执保存实际选择，之后可用 `status --detail` 查看 `completion`。[执行器](../../kernel/runtime.py) · [验收](../../capabilities/evidence/acceptance.py) · [存储](../../kernel/store.py)
