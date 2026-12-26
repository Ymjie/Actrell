# Actrell 内核 · 统一 Python 请求接口

**目标**　调用者可以在纯 Python 中创建工作项、发现可用动作、预检、提交和重放请求。内核完整定义每个动作需要什么、谁能执行、如何提交以及失败后怎样恢复。

本计划承接架构 API 5 的事务执行器，范围限定在内核公开接口、请求契约和执行语义。架构作者继续通过只读事实视图和 `guidance`、`decide`、`observe`、`acceptance` 定义协作策略。[内核重构记录](KERNEL_REFACTOR_PLAN.md)

## 为什么需要这次改动

以委派为例，调用者只想让成员核对订单，业务上只需提供角色、问题和职责。目前直接构造这样的 `Request`，执行时仍会读取 `input`、`outputs`、`output_dir`、`supersede` 等可选字段。缺少外部补齐的默认值，合法的最小请求就可能触发 `AttributeError`。[委派实现](../../capabilities/delegation/sessions.py) · [参数来源](../../cli/work_item.py)

| 现有基础 | 需要补齐的能力 |
| --- | --- |
| `Request(action, params)` 已供执行器和架构驱动使用 | 根据动作校验字段、填入默认值、生成规范参数，调用者可以省略可选项。[公开类型](../../capabilities/contract.py) |
| `PARAMETERS`、`action_mode`、`dispatch` 分别维护必填项、动作模式和执行分派 | 用同一份动作契约支持描述、校验和执行，让上下文中的参数提示与实际要求一致。[动作资格](../../capabilities/delegation/context.py) · [执行器](../../kernel/runtime.py) |
| `execute` 已处理授权、回执、预检、冲突重试和提交 | 对外封装工作项的创建与打开，统一处理普通查询、成员接单和架构扩展。调用者只接触公开对象。[事务与存储](../../kernel/store.py) |
| 多种失败都抛出 `ValueError` | 调用者能按异常类型和结构化字段区分参数、权限、修订、重复请求和状态问题。 |

## 目标接口

以下示例展示拟议的公开接口。假设项目已加载 `flow` 测试架构，`main` 是可以委派任务的主会话。`Runtime` 是可写的内核入口，`capabilities.contract.Kernel` 是驱动求值时使用的只读视图。项目、架构加载器和身份材料由调用环境提供，内核在打开工作项及每次执行时核验适用的身份和权限。

```python
from actrell.capabilities import ExecutionOptions, Request, Runtime

runtime = Runtime(project, load_model)
created = runtime.activate(
    Request("activate", {"outcome": "核对重复订单", "architecture": "flow"}),
    actor=main,
)
work = runtime.open(created["work_id"], actor=main)

available = work.describe()
context = work.execute(Request("context"))
request = Request("delegate", {
    "role": "member",
    "question": "哪些订单号重复？",
    "responsibility": "核对订单编号并说明依据",
})
preview = work.execute(request, options=ExecutionOptions(check=True))
options = ExecutionOptions(request_id="orders-1", expected_revision=preview["revision"])
first = work.execute(request, options=options)
replayed = work.execute(request, options=options)
assert replayed["reused"]
assert first["assignment"]["assignment_id"] == replayed["assignment"]["assignment_id"]
```

`runtime.activate` 建立首个阶段和初始快照。`runtime.open` 绑定工作项与操作者，返回轻量句柄。每次执行读取相应快照，跨请求只保留定位和身份信息。`work.describe()` 描述当前可用动作，`work.describe(name)` 返回指定可见动作的参数契约。描述结果带修订号和架构实例标识，提交时按最新事实复核。

| 对象 | 由谁提供 | 含义 |
| --- | --- | --- |
| `Actor` | 创建或打开工作项时提供 | 主会话或成员的身份依据、能力上限。成员按委派和接单凭据校验。 |
| `Request` | 调用者 | 动作和业务参数。沿用 `action`、`params`，驱动收到只读参数。 |
| `ExecutionOptions` | 调用者按需提供 | `request_id` 用于写入去重，`expected_revision` 约束首次提交，`stage` 指定历史查询，`check` 表示预检。 |
| `WorkItem` | 内核 | 当前求值使用的事实和事务草稿。 |
| `Decision` | 架构驱动 | 决策结果、拒绝原因及待核验的受限操作。 |
| 执行结果 | 内核 | 沿用可序列化的结果映射，包含工作项、修订、状态和动作结果。重放标明原提交修订与阶段。 |

## 动作契约

每个基础动作在内核中声明一份 `ActionSpec`，记录动作模式、参数定义、支持的执行选项和处理函数。参数定义可采用不可变的 `dataclass`，由字段和默认值推导必填项、类型与多值规则，跨字段约束由对应校验函数处理。运行时按当前实例的 `actions` 声明解析 `coord:名称`，由架构的 `decide` 处理扩展动作。[扩展示例](../../tests/catalog/flow/architecture.json) · [示例驱动](../../tests/catalog/flow/driver.py)

| 动作 | 模式 | 最小请求与校验重点 |
| --- | --- | --- |
| `context` | 读 | 空参数取得完整上下文。成员待绑定时返回 `pending`，已关闭时返回 `stop` 和原因。 |
| `delegate` | 写 | 必填 `role`、`question`、`responsibility`。多值字段缺省为空序列，`output_dir`、`task_key` 缺省为 `None`。 |
| `publish` | 写 | 单项提供 `name`、`path`、`format` 和可选 `sources`。批量提供非空 `rows` 与请求 ID。统一逐行规范化并保留单项和批量的结果形态。 |
| `handoff` | 写 | 核对直接上级和绑定会话。引用已有回复或随交接登记原话时，执行对应的字段组合与授权检查。 |
| `session` | 操作建议 | 核实目标和控制权限，返回操作建议。 |
| `coord:vote` | 由实例声明 | 示例架构要求字符串 `choice`。执行时核对实例、动作权限及当前轮次的策略。 |

动作契约校验请求的字段及组合。`authorize` 校验操作者、能力和当前状态。各运行时模块核实来源版本、委派关系、交接及验收依据。`describe` 和 `context` 复用这些规则，按身份给出可用动作、仍需填写的参数和可见的受阻原因。仅用于内部授权的 `grant-inputs` 等权限由受限操作检查。

## 一次请求怎样执行

1. **解析与定位**　固定调用者提交的输入，核验身份，确定工作项、阶段和架构实例。按目标动作的声明校验类型、补齐默认值，拒绝未知字段。身份、能力和回执来源由执行上下文确定。
2. **查询与重放**　读请求返回当前身份可见的事实。带请求 ID 的正式写入先按工作项、操作者和请求 ID 查找回执，核对动作、原实例和规范参数。匹配时返回原提交信息，登记类动作复核文件内容与来源有效性。首次提交检查预期修订和当前授权。
3. **策略与操作**　需要策略判断时向驱动提供只读视图。内核在同一草稿中核验并执行基础行为和受限操作，按实际变化调用 `observe`。终验和阶段切换先计入拟关闭委派，再核对剩余义务。[策略求值](../../kernel/policy.py) · [验收](../../capabilities/evidence/acceptance.py)
4. **预检与提交**　预检返回拟发生的变化并丢弃草稿。查询、操作建议和预检均不占用写入请求 ID。正式写入在锁内复查修订与文件身份，以 `work.json` 的原子替换为提交点，关联事实、架构快照和成功回执。文件交付沿用预留、发布、签收及中断恢复流程。[存储](../../kernel/storage.py) · [交付](../../capabilities/delivery/transactions.py)
5. **冲突与恢复**　并发冲突时沿用已固定的输入和目标实例，重新读取事实并求值。显式旧修订返回冲突。阶段切换成功后，原请求凭原修订和请求 ID 重取回执。进程重启后重新打开工作项，通过 `resume` 恢复在途记录。

规范化决定请求是否等价。同一操作者用相同请求 ID 重试 `delegate` 时，省略 `input` 与传入 `input=[]` 应命中同一回执。具有业务差异的值要分别保留，例如验收策略省略 `evidence` 表示使用适用证据，显式空列表表示选取零条证据。批次顺序和成员回复原文也需要保留。

## 失败与正常等待

预期的请求失败以 `KernelError` 为基类，提供稳定错误类型、可读说明和适用的结构化字段。调用者按类型处理，测试断言类型和字段。

| 错误类型 | 典型情况 | 可用于恢复的信息 |
| --- | --- | --- |
| `InvalidRequest` | 必填项缺失、类型错误、字段组合冲突 | 动作、字段路径或批次行号 |
| `PermissionDenied` | 操作者缺少权限、委派超出授权范围 | 动作和允许公开的原因 |
| `RevisionConflict` | 首次提交的预期修订已过期 | 预期修订和当前修订 |
| `RequestConflict` | 同一请求 ID 对应不同动作、参数或文件内容 | 请求 ID 和冲突类别 |
| `InvalidState` | 阶段已封存、输入版本失效 | 相关阶段、版本或状态 |

待绑定、成员停止和验收存在缺口是可预期的业务结果，分别使用 `pending`、`stop`、`ready=false` 与 `gaps` 表达。调用者可直接依据结果决定下一步。

## 分阶段任务与验收

- [x] **入口解耦**　CLI 从 `Runtime.action_schemas()` 和 `work.extension_schema()` 生成参数及帮助。目录按 `Runtime.permissions()` 校验已注册的动作、操作与授权。宿主通过 `Runtime.host_snapshots()` 和 `Runtime.host_access()` 关联事件。[渲染器](../../cli/work_item.py) · [分层守卫](../../tests/test_layers.py)

- [x] **一、由内核定义参数契约**　在 `kernel/schema.py` 定义基础动作契约和规范化规则，先覆盖 `context`、`delegate`、`publish`。以最小请求和显式默认值分别执行，验证参数等价、请求重放及错误字段定位。覆盖单项、批量和空批次。
- [x] **二、统一动作执行**　基础动作和 `coord:*` 共用契约校验、模式判断、授权与事务入口。将 `activate`、查询、写入及 `resume` 回执重放中隐含的参数要求显式化，移除执行器对 `SimpleNamespace` 的依赖。用 `flow` 验证投票、授予输入、观察失败回滚和实例切换。[策略测试](../../tests/test_policies.py)
- [x] **三、公开 Python 接口**　在 `capabilities/runtime.py` 封装创建和打开工作项，从 `capabilities/__init__.py` 导出公开类型。实现 `describe` 和 `execute`，让成员接单、停止反馈及增量上下文共用当前任务事实。用纯 Python 小任务完成创建、委派、绑定、发布、收件、采纳和终验。[成员任务](../../capabilities/delegation/tasks.py) · [回复记录](../../capabilities/delegation/replies.py) · [分层测试](../../tests/test_layers.py)
- [x] **四、稳定错误与恢复语义**　在 `kernel/errors.py` 定义领域错误，按失败发生的位置提供上下文。覆盖错误身份、失效来源、显式旧修订、同 ID 异参、并发重放和提交前后中断。核对失败后的事实、架构快照、修订和回执。[事务测试](../../tests/test_transactions.py)

## 完成标准

CLI 已经使用 `Runtime.activate` 和 `Runtime.handle` 执行请求。`extension_schema` 提供声明字段，`ExecutionOptions.instance_id` 将请求绑定到解析时的实例。Python 入口支持独立安装与运行。[接口与示例](../../docs/reference/runtime.md#python-请求接口) · [分层测试](../../tests/test_layers.py)

已补测嵌套输出字段的错误定位、不同目标的撤回与交接缺项、多来源授权变化及带缺口的终验预检。[参数回归](../../tests/test_requests.py) · [动作描述](../../tests/test_runtime.py) · [关闭预检](../../tests/test_architectures.py)

动态驱动已验证并发装载、装载失败后保留上次成功模块、宿主与回调的标准输出隔离，以及同一句柄并发重放只提交一次。

| 性质 | 可复核的结果 |
| --- | --- |
| 独立性 | 仅通过内核公开接口和注入的项目、架构、身份依赖即可完成协作生命周期。 |
| 自描述性 | 根据 `describe` 提供的字段和默认值能构造合法请求。授权变化后重新查询能看到对应变化。 |
| 一致性 | 给定相同快照、身份和规范请求，预检与正式执行的策略结论及业务变化一致。预检保留原修订。 |
| 原子性 | 同一笔本地提交中的协作事实、实例状态和成功回执一起生效。批次中一项失败或观察器拒绝时整笔回滚。 |
| 幂等性 | 同一身份并发重试相同写入请求 ID 只发生一次本地提交，重复发布取得原版本。 |
| 可恢复性 | 在提交前后分别中断，再次打开工作项能区分待执行请求与已提交结果，并可接续未完成的交付。 |
