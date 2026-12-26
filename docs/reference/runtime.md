# Python 运行时与实例存储

## 架构和实例

用 `Runtime(project_root, *, config=None, storage=None)` 指定项目路径、配置覆盖项和可选的存储对象。每个运行时按配置维护自己的架构注册表，完整分发默认启用随包提供的内置架构，按配置导入实现。省略包内的 `architectures/` 目录时默认列表为空，显式配置缺失的名称会报错。

| API | 结果 |
| --- | --- |
| `runtime.config` | 生效配置的独立副本，含后端选择和项目模块列表 |
| `runtime.register(module)` | 注册已导入的 Python 架构，同名重复注册触发 `DeclarationError` |
| `runtime.architectures()` | 架构的名称、版本和用途列表 |
| `runtime.describe(name)` | 初始化契约、参数模板和使用说明 |
| `runtime.activate(name, params)` | 创建独立实例并返回 `Instance` 句柄，初始修订号为 1 |
| `runtime.instances()` | 当前项目的实例 ID、架构及版本、修订号 |
| `runtime.open(instance_id)` | 按实例绑定的架构和版本打开句柄 |

打开时要求注册版本与存储版本一致。实例数据只保存架构名称和版本，Python 代码来自运行时注册的模块。

| 句柄 API | 结果 |
| --- | --- |
| `instance.id` | 持久化实例 ID |
| `instance.state` | 最新完整业务状态的独立副本 |
| `instance.context(ref=None, memory_id=...)` | 运行摘要或指定引用详情，按需附带独立记忆 |
| `instance.propose(params)` | 提议工作并返回 work_id |
| `instance.advance()` | 检验完成、调度、返回进展和决策上下文 |
| `instance.claim(limit=None, work_id=...)` | 返回 works 数组，逐项含领取凭据和表单 |
| `instance.submit(claim, params, form=..., by=...)` | 提交或管理领取，返回结果引用及工作状态 |
| `instance.memory(memory_id=None, content=..., version=...)` | 创建、读取和更新 Markdown 工作记忆 |

参数约定与命令见[宿主指南](../../actrell/SKILL.md)，动态工作与契约见[内核手册](../../actrell/references/authoring.md)。

## 存储配置

`Runtime(root, config={"storage": {"backend": "sqlite"}})` 和 CLI 共用项目根的 `.actrell/config.json`。内置默认值、项目配置、Python 的 `config` 依次覆盖同名设置。传入 `storage` 对象时优先使用该对象。`runtime.config` 返回独立副本，`storage.resolved_backend` 显示实际选择，缺少环境支持时由 `storage.error` 给出原因。

| 配置键 | 默认值 | 说明 |
| --- | --- | --- |
| `storage.backend` | `auto` | 可指定 `file` 或 `sqlite`。自动模式优先识别已有目录或数据库，新路径优先选择支持 POSIX 锁的文件后端 |
| `storage.path` | `.actrell/instances` | 目录或 SQLite 数据库文件，相对路径基于项目根目录 |
| `storage.timeout_ms` | `5000` | 写锁等待毫秒数，0 表示立即返回，超时抛出 `StorageBusy` |

查询配置和架构时无需打开存储。指定后端与路径类型不符、所需模块缺失时，访问实例会抛出 `InvalidState`。

## 架构配置与项目模块

```python
from actrell import Runtime

runtime = Runtime(".", config={
    "architectures": {
        "builtins": ["goal-acceptance", "quorum-vote"],
        "defaults": {"quorum-vote": {"quorum": 2}},
    }
})
assert runtime.describe("quorum-vote")["inputs"]["quorum"]["default"] == 2
```

- `architectures.builtins` 按配置顺序启用内置架构，空数组可关闭全部内置架构。两层配置中的同名列表整项替换。
- `architectures.defaults` 以架构名、启动参数名为键逐项覆盖。注册架构时核对参数名与类型。提供默认值的必填参数变为可选。`describe()` 和 `activate()` 共享更新后的契约，显式参数优先。配置变动只影响新运行时创建的实例。
- `architectures.modules` 列出项目根目录下的 Python 模块，如 `actrell_architectures.counter` 或 `actrell_architectures.review`。项目内依赖用相对导入，例如 `from .helper import START`。Actrell 为每个规范项目路径建立独立的包命名空间，允许同一进程使用多个项目的同名模块。
- 首次发现或使用架构时，运行时按配置顺序导入项目模块并执行其 Python 代码。修改模块列表后，新运行时使用最新配置。即使导入失败，仍可用 `config` 和 `instances` 查看配置和实例列表。
- `--register` 与 `runtime.register()` 在当前运行时显式注册模块。CLI 会跳过已在配置中列出的同名模块。

## 开发发现

`runtime.describe(name, development=True)` 与 `architectures 名称 --dev` 返回定义的模块路径、原始启动参数、动作签名与可选的组成关系。组合复用原定义，只有直接创建的架构应用自身的项目默认值。项目模块路径相对于项目根目录。

`from actrell.composition import atoms` 后调用 `atoms()` 获取目录，或把目录返回的名称传给 `atoms(name)` 查看详情，与 CLI `atoms [名称]` 对应。原子目录可单独分发，查询时无需加载工作项目。完整架构同样可以作为部件，见[组合用法](architecture.md#复用已有架构)。

## 并发、预演与重试

写操作可传 `options=ExecutionOptions(request_id="one", expected_revision=3)`。同实例同请求号和相同参数优先重放首次结果，提交参数按冻结表单补齐默认值。冲突分别触发 `RequestConflict` 和 `RevisionConflict`。使用 `check=True` 预演时丢弃修改和回执，推进预演只返回 `would_complete`。业务状态及工作变化每次事务递增一次修订。更新记忆只增加对应记忆的版本。

输入拒绝返回 `InvalidRequest` 和相应字段路径。过期领取、无效状态触发 `InvalidState`，业务拒绝使用 `ValueError`。异常使本次提交整体回滚。

## 注入存储

用 `Runtime(root, storage=backend)` 传入实现 `actrell.Storage` 的对象。`actrell.Transaction` 描述写事务。两个 Protocol 可用结构化类型实现。参考[内存后端示例](../../tests/cases/test_storage.py)。

- `create(snapshot)` 原子创建实例并拒绝重复 ID。快照包含 `id`、`architecture`（`name` 和 `version`）、`revision` 和 `state`。另含 works、results、memories、events 和 sealed 分区。初始修订号为 1。
- `read(instance_id)` 返回独立快照。`instances()` 按 ID 排序返回 `instance_id`、`architecture`、`revision` 组成的对象列表。
- `transaction(instance_id)` 返回上下文管理器，串行化同一实例的写入，取得写权限后把最新快照放在 `transaction.snapshot`。运行时直接修改这份草稿。
- `receipt(request_id)` 返回 `signature`、`revision`、`result` 组成的回执，未命中返回 `None`。`commit(request_id, receipt)` 在返回前原子持久化草稿和回执，两个参数可同时为 `None`。退出时丢弃未提交的草稿并释放资源。

## 落盘与恢复

### SQLite

每个项目使用一个启用 WAL 和 `synchronous=FULL` 的数据库。实例列表只读取 `instances` 表的元数据。格式 ACT2 将业务、运行记录和记忆分别保存为 JSON，`receipts` 表以实例 ID 和请求 ID 为联合主键。每次操作独立连接，写动作在 `BEGIN IMMEDIATE` 后读取快照，同一事务提交状态与回执。读写可以并行，项目内的写事务串行执行。中断后用相同的请求 ID 和参数重试。

### File

默认路径下每份实例使用 `.actrell/instances/<instance_id>/instance.json` 和独立的 `instance.lock`。格式 2 的文档包含上述快照分区及 `schema_version`、`id`、`architecture`、`revision`、业务 `state` 和请求回执 `requests`。

写操作取得实例锁后读取最新快照。状态发生变化时递增一次修订。首次提交带请求 ID 的操作即使状态相同也会保存回执。运行时将状态和回执写入同一临时文件，同步后原子替换实例文档，再同步目录。

进程在替换前退出时，重新打开可读到上一次完整提交。替换后退出时，重新打开能读到新状态和回执。调用方用原请求 ID 和原参数重试即可。下一次加锁写入时清理该实例残留的临时文件。
