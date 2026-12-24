# Trellis 架构 API 5

[文档首页](../README.md) · [运行时接口](runtime.md) · [版本记录](../CHANGELOG.md)

## 声明和权限

将一个架构放在独立目录。项目的 `.trellis/config.json` 通过 `architectures` 指定额外的架构目录，名称取每个子目录的目录名。`discover --detail` 报告各声明的 `architecture_api` 和 `compatible`。显式选择旧版本会得到版本诊断。外部示例见 [basic](../../tests/catalog/basic/architecture.json) 和 [flow](../../tests/catalog/flow/driver.py)。

最小静态架构只需 `architecture.json` 和 `main.md`。省略 `default_criterion` 时，只有显式传入的 `--criterion` 形成验收条件。设为 `outcome` 后，当前阶段缺少显式条件时使用目标描述。

```json
{
  "schema_version": 1,
  "architecture_api": 5,
  "version": "1",
  "title": "独立核对",
  "main": "main.md",
  "default_criterion": "outcome",
  "permissions": {"main": ["add-input", "publish", "evidence", "finish", "resume"]}
}
```

`roles` 将角色名映射到相对指南路径。`identities` 可将多个角色映射到同一权限身份，`main` 保留给主会话。

`requires` 指定宿主前提，`features` 列出架构支持的特性，`required_features` 指定每次激活都需要的特性，`feature_requires` 将架构特性映射到宿主能力。

每个阶段固定架构名称、版本、配置、实例 ID、默认条件和生效要求。更改驱动契约时递增架构的 `version`。

## 动态驱动

从以下测试架构中任选一个目录，单独复制到项目指定的外部架构目录下。静态示例使用 `solo` 名称，放在精简安装的空项目中可避免与同名内置声明冲突。

| 示例 | 可以参考的实现 |
| --- | --- |
| [Solo](../../tests/scenarios/solo) | 用声明与指南定义单人权限和默认条件。 |
| [Pipeline](../../tests/scenarios/pipeline) | 以 `task_key` 跟踪重派，按有效交接汇合依赖，更新已绑定成员的输入。 |
| [Debate](../../tests/scenarios/debate) | 通过 `coord inspect` 控制本轮可见范围，公开后投票并保存历轮结论。 |
| [Competing Solutions](../../tests/scenarios/competing-solutions) | 按采纳版本评分、稳定排序，选择赢家时关闭在途委派。 |

架构在声明中增加 `"driver": "driver.py"`，并在该文件中定义 `Implementation(Driver)`。架构代码是同进程执行的受信任 Python。通过相对导入组织本地模块，Trellis 依赖限于 [公开类型](../../core/architectures.py)。四个方法均可选，每次调用都可能在新对象上重新求值。

入口文件初始化和驱动方法均须通过返回值提供结果。写入标准输出会使当前请求失败。多个 Python 线程可以共享工作项句柄，分别求值驱动。提交时内核按修订复查，遇到冲突时可能再次调用驱动。需要跨请求保存的数据由 `observe` 返回。[并发回归](../../tests/test_runtime.py)

| 方法 | 输入和返回值 |
|---|---|
| `guidance(view)` | 返回可选的 `actions`、`steps`、`reply`、`wait`、`role_constraints` 和 `limits`。候选动作经权限和当前事实过滤。 |
| `decide(view, request)` | 返回 `Decision(result, operations, denial)`。`denial` 或抛出 `ValueError` 拒绝请求。`request.action` 是基础动作或 `coord:名称`，`request.params` 为只读参数。 |
| `observe(view, changes)` | 根据变更后的事实、提交前的 `view.state` 及有序的 `Change(event, details)` 返回下一份 JSON 对象。一次尝试对每个受影响实例调用一次。 |
| `acceptance(view, selection)` | 返回含可选 `gaps`、`evidence`、`versions`、`receipts` 的对象。由运行时逐项核实。 |

## 只读事实

`Kernel` 提供操作者、实例、角色权限、宿主能力、余量、设置和私有状态。`assignments`、`artifacts`、`deliveries` 按键投影，`evidence` 按登记顺序读取。`current(refs)` 和 `version_issue(ref)` 核实版本及来源，`accepted(ref)` 核查该版本当前是否已采纳。`accepted_refs(assignment_id)` 和 `accepted_receipt(assignment_id)` 分别返回有效采纳范围和回执有效性。`valid_evidence(id)` 和 `evidence_issue(id)` 单查证据。一个视图只用于当前身份、实例和事实快照。

### 原始回复与交接

- `view.replies[reply_id]` 返回不可变的 `RawReply`，包含委派与会话 ID、`turn_id`、原话 `message`、收件时的 `inputs`、来源、阶段、修订和 `late` 标记。
- `view.assignments[assignment_id].reply` 保存直接上级的交接判断。`verdict`、`summary` 和 `refs` 分别表示处置结论、核对说明和所列文件。`reply_id` 关联选中的原话，仅有上级摘要时为空。
- 首次收件产生 `reply-received`，交接产生 `returned`。在一次交接中登记原话时，`observe` 按这个顺序处理两项变化。迟到消息只存档，策略查询时应排除 `late` 记录。
- 动态指引可以根据已记录的初判和当前授权输入，从等待切换到复核。`decide` 独立检查动作的前置条件。[分阶段复核示例](../../tests/catalog/flow/driver.py)

## 扩展动作

在声明的 `actions` 中定义每个动作的 `mode` 和可选 `params`，在身份权限中加入对应的 `coord:名称`。参数类型为 `str`、`int`、`json` 或 `flag`，可用 `required` 和 `repeat` 指定必填与多值。JSON 参数接受 `-` 读取标准输入。只读动作可通过 `coord --stage s1 名称` 查看该阶段实例快照。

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
from trellis.core.architectures import Decision, Driver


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

基础动作按同名权限声明，原生建议使用 `native:get`、`native:create`、`native:bind`、`native:complete`。成员获准 `use-child-outputs` 时可见直接下级已被采纳的有效版本。会话控制、撤回、收件、采纳分别使用 `session`、`withdraw`、`receive`、`handoff`。[权限与上下文](../../core/access.py)

`Decision.operations` 接受一层受限操作。`GrantInputs(assignment_id, refs)` 需要 `grant-inputs` 权限，目标须为本实例已绑定的直接下级，授权者须能使用选中的版本。同名新版替换旧授权。`CloseAssignment(assignment_id, reason)` 需要 `close-assignment` 权限，主会话或直接上级按先子后父的顺序关闭在途委派。签收期间禁止关闭。宿主清理结果单独登记。
