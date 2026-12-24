# Trellis 架构 API 6

[文档首页](../README.md) · [运行时接口](runtime.md) · [版本记录](../CHANGELOG.md)

## 声明和权限

将一个架构放在独立目录。项目的 `.trellis/config.json` 通过 `architectures` 指定额外的架构目录，名称取每个子目录的目录名。发现接口的完整视图报告各声明的 `architecture_api` 和 `compatible`。显式选择旧版本会得到版本诊断。外部示例见 [basic](../../tests/catalog/basic/architecture.json) 和 [flow](../../tests/catalog/flow/driver.py)。

最小静态架构只需 `architecture.json` 和 `main.md`。省略 `default_criterion` 时，只有显式传入的 `criterion` 形成验收条件。设为 `outcome` 后，当前阶段缺少显式条件时使用目标描述。

```json
{
  "schema_version": 1,
  "architecture_api": 6,
  "version": "1",
  "title": "独立核对",
  "main": "main.md",
  "uses": ["provenance", "evidence"],
  "default_criterion": "outcome",
  "permissions": {"main": ["add-input", "publish", "evidence", "finish", "resume"]}
}
```

`roles` 将角色名映射到相对指南路径。`identities` 可将多个角色映射到同一权限身份，`main` 保留给主会话。角色、协议与交接文档使用抽象动作名。各入口按动作契约渲染参数。目录将 `Runtime.permissions()` 返回的授权集合与本架构声明的扩展权限合并，逐个身份校验。

`requires` 指定宿主前提，`features` 列出架构支持的特性，`required_features` 指定每次激活都需要的特性，`feature_requires` 将架构特性映射到宿主能力。

每个阶段固定架构名称、版本、配置、实例 ID、默认条件、生效要求、`uses` 和 `required_uses`。更改驱动契约时递增架构的 `version`。

### 按阶段选择能力

`uses` 缺省为 `[]`。纯文本协作可以委派、绑定、用摘要交接、管理私有状态和执行 `coord`。显式请求 ID 支持重放。未指定 ID 的普通单项写入按次执行。[最小动态架构](../../tests/catalog/minimal)

| 能力 | 开启的行为 |
| --- | --- |
| `provenance` | 登记原件、发布版本、授权输入、移交和核验文件来源。对应权限有 `add-input`、`publish`、`grant-inputs`、`use-child-outputs`。 |
| `evidence` | 允许 `evidence` 权限和 `default_criterion: outcome`。终验核对条件，签收和终验核对交付版本的证据覆盖。纯文字条件可单独启用。 |
| `delivery` | 允许 `deliver` 权限。要求同时启用 `provenance`。指定交付目录的工作项要求已签收且回读有效的回执。 |
| `replies` | 允许 `receive` 权限、交接内联原话、引用回复及迟到归档。单独的 `handoff` 权限可用于摘要交接，启用版本能力后也可采纳文件。 |

角色权限和宿主能力仍需分别满足。未知能力、重复声明、缺失依赖和与权限冲突的声明在装载时报告。用户明确条件要求 `evidence`，必交文件和移交版本要求 `provenance`，交付目录还要求 `delivery`。自动选择按这些要求过滤候选架构，显式激活和切换会复核。阶段默认条件在该阶段结束后失效。

## 动态驱动

从以下测试架构中任选一个目录，单独复制到项目指定的外部架构目录下。静态示例使用 `solo` 名称，放在精简安装的空项目中可避免与同名内置声明冲突。

| 示例 | 可以参考的实现 |
| --- | --- |
| [Solo](../../tests/scenarios/solo) | 用声明与指南定义单人权限和默认条件。 |
| [Pipeline](../../tests/scenarios/pipeline) | 以 `task_key` 跟踪重派，按有效交接汇合依赖，更新已绑定成员的输入。 |
| [Debate](../../tests/scenarios/debate) | 通过 `coord:inspect` 控制本轮可见范围，公开后投票并保存历轮结论。 |
| [Competing Solutions](../../tests/scenarios/competing-solutions) | 按采纳版本评分、稳定排序，选择赢家时关闭在途委派。 |

架构在声明中增加 `"driver": "driver.py"`，并在该文件中定义 `Implementation(Driver)`。架构代码是同进程执行的受信任 Python。通过相对导入组织本地模块，Trellis 依赖限于 [公开类型](../../capabilities/architectures.py)。四个方法均可选，每次调用都可能在新对象上重新求值。

入口文件初始化和驱动方法均须通过返回值提供结果。写入标准输出会使当前请求失败。多个 Python 线程可以共享工作项句柄，分别求值驱动。提交时内核按修订复查，遇到冲突时可能再次调用驱动。需要跨请求保存的数据由 `observe` 返回。[并发回归](../../tests/test_runtime.py)

| 方法 | 输入和返回值 |
|---|---|
| `guidance(view)` | 返回 JSON 对象。可选的 `actions` 是非空字符串组成的列表，候选动作经权限和当前事实过滤。其余字段原样进入 `context.guidance`，可由架构自定义。 |
| `decide(view, request)` | 返回 `Decision(result, operations, denial)`。`denial` 或抛出 `ValueError` 拒绝请求。`request.action` 是基础动作或 `coord:名称`，`request.params` 为只读参数。 |
| `observe(view, changes)` | 根据变更后的事实、提交前的 `view.state` 及有序的 `Change(event, details, observe=True)` 返回下一份 JSON 对象。内核逐条过滤 `observe=False` 的事件，每次尝试只对仍有可观察事件的实例各调用一次。 |
| `acceptance(view, selection)` | 返回含可选 `gaps`、`evidence`、`versions`、`receipts` 的对象。由运行时逐项核实。 |

## 只读事实

`view.uses` 是当前实例启用能力的只读集合。关闭的能力在 `artifacts`、`evidence`、`deliveries` 和 `replies` 中提供空投影。版本查询、证据查询和交接核验遵循同一边界。已选证据或交接依赖文件时，只有启用 `provenance` 的阶段能核实该依据。

`Kernel` 提供操作者、实例、角色权限、设置和私有状态。用 `view.ext(能力名)` 读取当前快照的不可变投影，用 `view.query(能力名, 查询名, *参数)` 调用已注册查询。每个视图只适用于当前身份、实例和事实快照。

| 能力 | 投影与查询 |
| --- | --- |
| `delegation` | `assignments`、`replies`、宿主能力与余量。`related_assignments` 按执行者关联其他委派。 |
| `provenance` | `artifacts` 按引用读取，`current`、`version_issue` 和 `accepted` 核实来源、版本与采纳状态。 |
| `evidence` | `criteria`、`user_criteria` 和按登记顺序读取的 `evidence`。`valid_evidence`、`evidence_issue`、`accepted_refs` 和 `accepted_receipt` 核验证据及采纳范围。 |
| `delivery` | `deliveries` 按签收 ID 读取。 |

### 原始回复与交接

- `view.ext("delegation").replies[reply_id]` 返回不可变的 `RawReply`，包含委派与会话 ID、`turn_id`、原话 `message`、收件时的 `inputs`、来源、阶段、修订和 `late` 标记。
- `view.ext("delegation").assignments[assignment_id].reply` 保存直接上级的交接判断。`verdict`、`summary` 和 `refs` 分别表示处置结论、核对说明和所列文件。`reply_id` 关联选中的原话，仅有上级摘要时为空。
- 首次收件产生 `reply-received`，交接产生 `returned`。在一次交接中登记原话时，`observe` 按这个顺序处理两项变化。迟到消息只存档，策略查询时应排除 `late` 记录。
- 用 `view.query("delegation", "related_assignments", id, request)` 查询拟绑定的执行者参与过的其他委派。已绑定时省略末尾的 `request`。策略依据返回的委派 ID 核对上游作者。主角色和复核者的指引随阶段要求、初判和授权动态变化，`decide` 独立检查动作的前置条件。[共享复核策略](../../architectures/policies/review.py)

## 扩展动作

在声明的 `actions` 中定义每个动作的 `mode` 和可选 `params`，在身份权限中加入对应的 `coord:名称`。参数类型为 `str`、`int`、`json` 或 `flag`，可用 `required` 和 `repeat` 指定必填与多值。Python 请求按声明中的原名传入参数。

扩展参数与执行选项分别传递，扩展声明与请求绑定到同一个阶段实例。[命令行映射](../README.md#查询当前动作)

下面的声明片段与前面的最小声明合并使用。

```json
{
  "driver": "driver.py",
  "actions": {
    "note": {"mode": "write", "params": {"text": {"required": true}}},
    "list": {"mode": "read"}
  },
  "permissions": {"main": ["coord:note", "coord:list", "evidence", "finish", "resume"]}
}
```

```python
from trellis.capabilities.architectures import Decision, Driver


class Implementation(Driver):
    def decide(self, view, request):
        if request.action == "coord:list":
            return Decision(view.state.get("notes", ()))
        if request.action == "coord:note":
            return Decision({"text": request.params["text"]})
        return Decision()

    def observe(self, view, changes):
        notes = list(view.state.get("notes", ()))
        for change in changes:
            if change.event == "coord" and change.details["action"] == "coord:note":
                notes.append(change.details["result"]["text"])
        return {"notes": notes}
```

基础动作按同名权限声明，原生建议使用 `native:get`、`native:create`、`native:bind`、`native:complete`。成员获准 `use-child-outputs` 时可见直接下级已被采纳的有效版本。会话控制、撤回、收件、采纳分别使用 `session`、`withdraw`、`receive`、`handoff`。[权限与上下文](../../capabilities/delegation/context.py)

`Decision.operations` 接受一层受限操作。`Operation("provenance", "grant-inputs", {"assignment_id": key, "refs": refs})` 需要 `grant-inputs` 权限，目标须为本实例已绑定的直接下级，授权者须能使用选中的版本。同名新版替换旧授权。`Operation("delegation", "close-assignment", {"assignment_id": key, "reason": reason})` 需要 `close-assignment` 权限，主会话或直接上级按先子后父的顺序关闭在途委派。签收期间禁止关闭。宿主清理结果单独登记。
