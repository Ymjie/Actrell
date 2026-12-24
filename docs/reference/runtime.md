# 运行时接口

[文档首页](../README.md) · [内置架构](architecture.md) · [委派与接班](cli.md#接班与切换阶段)

## 项目与存储

项目根目录下的 `.trellis/config.json` 使用格式 2。支持 `default_architecture`、`settings` 和 `hosts`。项目可以使用以下设置限制共享协作人数和宿主可用能力。[项目配置](../../project.py)

```json
{
  "schema_version": 2,
  "default_architecture": "shared-work",
  "settings": {"shared-work": {"max_members": 5, "member_delegation": false}},
  "hosts": {"codex": {"available": ["offline", "local-files", "delegation", "control"]}}
}
```

运行时读取 `.trellis/work/<工作项 ID>/work.json`，仅接受格式 7。工作项直接保存目标、约束、验收条件、主会话历史、原生目标、委派、回复、文件版本、证据和签收记录。主会话与各成员分别保存请求回执。`entry.json` 存放派生成员入口所需的种子。[创建与工作区](../../lib/work.py) · [会话绑定](../../binding.py)

每个阶段记录架构名、版本、实例 ID、设置快照、持续要求、阶段要求和继承版本。`snapshots/inst-<标识>/r<修订号>.json` 保存实例私有状态，`stages` 中的 `snapshot` 指向已提交文件。切换架构会创建独立实例。旧工作项的版本错误会在读取时报告。[事务存储](../../kernel/store.py)

## Python 请求接口

在包含 `trellis/` 的项目根目录运行以下示例。它用共享架构提交一条笔记，再读取工作板。

```python
from pathlib import Path
from trellis import Actor, ExecutionOptions, Project, Request, Runtime
from trellis.hosts import Host

project = Project(Path.cwd())
host = Host("codex", project)
main = Actor(host.environment)
runtime = Runtime(project)
created = runtime.activate(Request("activate", {
    "architecture": "shared-work", "outcome": "核对订单",
}), actor=main)
work_id = created["work_id"]
work = runtime.open(work_id, actor=main)
schema = work.command_schemas()["note"]
options = ExecutionOptions(request_id="note-1", instance_id=schema["instance_id"])
work.execute(Request("note", {"text": "原件已核对"}), options=options)
events = work.execute(Request("board"))["result"]["events"]
assert events[0]["text"] == "原件已核对"
```

`runtime.handle(work_id, actor=...)` 延迟读取，`runtime.open` 立即验证工作项和凭据。每次执行都重新读取持久化状态。自有宿主可以向 `Actor` 提供项目、身份观察、支持的特性、可用特性和恢复操作。[Python 回归示例](../../tests/test_runtime.py)

`work.command_schemas()` 提供当前架构的公开命令、字段和实例 ID。`work.describe()` 根据当前参与者、权限和业务状态返回可用动作、缺失字段及操作目标。指定单个动作可用 `work.describe("delegate")`。查询历史工作板时使用 `work.command_schemas(stage="s1")` 与 `work.execute(Request("board"), options=ExecutionOptions(stage="s1"))`。历史阶段仅开放由原架构声明的只读命令。[命令范围测试](../../tests/test_cli_schema.py)

### 请求参数

`Request(action, params)` 和 CLI 共用字段定义。`ExecutionOptions` 接受 `request_id`、`expected_revision`、`stage`、`check` 和 `instance_id`。命令行的 `--revision` 对应 `expected_revision`。实例 ID 可将执行绑定到解析命令时的阶段，避免切换期间写入另一实例。[命令描述](../../lib/commands.py)

- 委派必填 `role`、`responsibility` 和 `question`。重放同一请求返回原入口。成员用 `Actor(assignment_id=..., member_key=...)` 取得自己的任务。
- 单项发布使用 `name`、`path`、`format` 和可选的 `sources`。批量登记仅传有序非空的 `rows` 并指定请求 ID。整批一次提交，错误的 `index` 从零开始。[请求验证](../../tests/test_requests.py)
- Python 参数名使用下划线。例如 `review` 的 `evidence_id` 对应 CLI 的 `--evidence-id`，`facts` 的 `source_agent` 对应 `--source-agent`。
- `check=True` 预演写操作，返回原修订和拟议变更。正式切换阶段需要修订号与请求 ID，签收需要请求 ID。已提交的同一请求返回 `reused`、`committed_revision` 和 `committed_stage`。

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

`spawn(request)` 默认接收参数数组形式的 `entry`。适配器可声明 `ENTRY_FORMAT = "text"` 接收已经渲染的完整入口说明。CLI 生成可独立执行的成员命令，宿主按需转换为文本。事件桥从命令中解析关联信息，注入任务时与 CLI 共用动作契约生成的命令示例。[CLI 渲染](../../cli/rendering.py) · [宿主入口](../../hosts/member_entry.py) · [命令示例](../../cli/commands.py) · [事件桥](../../hosts/codex/bridge.py)

`Host.observe_assignment` 按直接上级权限提交创建观察、绑定和收件。宿主先用 `host:launch` 记录 `assignment`、`parent_thread`、`call_id` 和可选的 `name`，取得结果后再用同一调用补充 `session_id` 和 `thread_id`。`team` 用 `awaiting-creation-receipt` 标识等待结果，用 `awaiting-thread` 标识已有控制路径、等待实际线程，用 `created` 标识已创建待绑定。`bind` 复核记录与身份后开放材料。此观察入口由宿主调用。[调用示例](../../tests/test_host_observations.py)

适配器按需提供 `identity`、`spawn`、`control`、`native_sync`。`FEATURES` 和可用方法决定能力。`execution=proposal` 表示由宿主执行的建议，真实会话操作发生在事务提交之后。已验证的主会话更替需由宿主为 `resume` 提供接管证明。[宿主入口](../../hosts/__init__.py)

以下示例使用上文创建的 `host` 和 `work_id`。`assignment_id` 和 `member_key` 来自该成员的专用入口。

```python
task = host.member_context(work_id, assignment_id, member_key)
update = host.member_context(
    work_id, assignment_id, member_key, brief=True, previous=task
)
```

### Codex 项目接入

在项目根目录安装项目技能与 Hooks。已有技能链接时，升级后重新运行 `enable` 即可更新匹配范围和事件列表。在 Codex 中按提示信任项目及变更的 Hooks。

```sh
mkdir -p .agents/skills
ln -s ../../trellis/hosts/codex .agents/skills/trellis
python3.12 -IBS trellis/hosts/codex/hooks.py enable
python3.12 -IBS trellis/hosts/codex/hooks.py status
```

项目只注册 [Codex 入口](../../hosts/codex/SKILL.md)。入口按文件路径引用 [通用 Skill](../../SKILL.md)。`status` 核对项目文件，`disable` 移除本项目的 Trellis 配置。技能脚本依次查找 `TRELLIS_PYTHON`、项目解释器和 PATH 中的 `python3.12`。

| 时机 | Codex 接收的内容 |
| --- | --- |
| `SessionStart` 主会话 | 唯一匹配时恢复工作摘要，活动阶段附上角色说明、动作和当前提示。多个匹配时只列候选工作项。 |
| `SubagentStart` 或成员接续 | 已绑定的成员获得本人的当前任务。绑定前通过启动消息里的接单入口等待，已结束的委派仅返回停止信息。 |
| `PostToolUse` 主会话 | 从命令及结果定位工作项，核对主线程，重新读取 `context --brief`。命令已显示相同的下一步时跳过重复注入。 |
| `Stop` 主会话 | 重新核对本轮关联工作项。当前步骤仍标记 `required` 时提示续行一次。 |

架构决定当前步骤。CLI 和事件桥按同一份命令定义显示用法。[团队指引](architecture.md#团队流程) · [事件桥](../../hosts/codex/bridge.py)

Codex 按实际授权执行 `call.tool`，原样传入 `call.arguments`。保留消息中的关联标记和完整入口。Hooks 通过父线程和工具调用 ID 关联创建回执。V1 使用 `agent_id`，V2 使用返回的任务路径控制会话，使用 `agentThreadId` 识别线程。线程信息缺失时，成员从 Bash 执行消息里的完整入口供 Hook 核验。以实际线程和轮次 ID 关联回复。

创建与线程已确认、等待绑定时，可用 `python3.12 -IBS trellis/hosts/codex/hooks.py recover --work "$WORK_ID"` 继续绑定并读取摘要。

App Server 可将 `item/completed` 或带完整结果的 `turn/completed` 通知作为 JSON 送入 `python3.12 -IBS trellis/hosts/codex/hooks.py event` 的标准输入。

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

CLI 在这份任务上生成 `publish_commands`。宿主可直接呈现同一组参数。需要比较自行渲染的两份成员任务时，可调用 `trellis.lib.tasks.changes(previous, current, brief=True)`。`capacity` 可提供 `remaining_depth`、`remaining_slots`。成员入口独立读取任务，直接上级保留真实会话标识和委派对应关系。

`previous` 需要同一工作项、操作者、架构实例的上次任务。取增量时保留返回头里的工作项、操作者、阶段、修订与状态，按 `changes` 覆盖同名字段，删除 `removed` 中的字段。简版省略完整角色指南。停止或等待状态直接替换当前任务。比较过程只读，每次重新核对授权、路径和文件有效性。[任务投影](../../lib/tasks.py)

### 收件与确认

```python
receipt = host.receive_reply(
    work_id, assignment_id, session_id, turn_id, message,
    request_id=request_id,
)
reply_id = receipt["reply"]["reply_id"]
```

`Host.receive_reply` 使用直接上级的权限。上级本身也是成员时，额外提供该上级的 `parent_id` 和 `member_key`。在命令行登记原话用 `receive`。宿主登记的来源为 `host`，手动登记为 `caller_reported`。

运行时核对已绑定的会话。委派、会话和轮次共同确定 `reply_id`。同轮同文复用首次原话和材料范围，后续轮次单独记录。直接上级在 `handoff` 中选择原话和采用的文件版本。文字判断依赖当轮收到时的授权输入，文件交接按明确选中的版本核验来源。[收件实现](../../lib/replies.py)

多级委派的上级和下级都已关闭时，宿主仍可携带原直接上级的凭据，按原阶段权限归档下级已绑定会话的迟到消息。接班者可在 `team --detail` 中按 `late_reply_ids` 追溯。归档只追加原话，保留封存的架构快照和原采纳决定。已关闭的成员入口只返回停止信息。[跨阶段回归](../../tests/test_replies.py)

## 验收与提交

1. 请求按工作项、阶段与身份选择架构命令，校验参数和重放回执，再核对权限和当前业务条件。
2. 架构在草稿中执行处理函数。预演、校验失败和验收有缺口时，持久化修订保持原值。`status` 可预查签收与终验条件。
3. 提交时持有 `work.lock`，复查修订和文件身份，写入私有快照，再原子替换 `work.json`。并发冲突会从新草稿重试。`resume` 清理中断写入产生的临时文件。[请求执行](../../lib/execution.py) · [提交测试](../../tests/test_kernel.py)
4. 文件签收依次预留、复制、独占发布和回读核验。`delivery.lock` 串行化复制，恢复时按原架构复查验收。中断后执行 `resume` 对账。`status --detail` 的 `completion` 保存终验时选中的版本、证据和回执。[签收事务](../../lib/delivery.py) · [验收](../../lib/acceptance.py) · [中断恢复测试](../../tests/test_transactions.py)
