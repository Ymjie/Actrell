# Trellis 架构 API 5

每个工作项用一个本地事务关联协作事实、当前阶段、架构实例快照和请求回执。宿主执行真实会话操作，架构在授权范围内决定分工与收敛方式。工作项格式 5、架构 API 5、宿主 API 4、项目配置格式 2 各自独立校验。

## 协作架构

将一个架构放在独立目录。项目的 `.trellis/config.json` 通过 `architectures` 指定额外的架构目录，名称取每个子目录的目录名。`discover --detail` 报告各声明的 `architecture_api` 和 `compatible`。显式选择旧版本会得到版本诊断。当前仓库的三个内置架构等待适配。外部示例见 [basic](../tests/catalog/basic/architecture.json) 和 [flow](../tests/catalog/flow/driver.py)。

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

`roles` 将角色名映射到相对指南路径。`identities` 可将多个角色映射到同一权限身份，`main` 保留给主会话。`requires` 指定宿主前提，`features` 列出架构支持的特性，`required_features` 指定每次激活都需要的特性，`feature_requires` 将架构特性映射到宿主能力。每个阶段固定架构名称、版本、配置、实例 ID、默认条件和生效要求。更改驱动契约时递增架构的 `version`。

### 动态驱动

架构在声明中增加 `"driver": "driver.py"`，并在该文件中定义 `Implementation(Driver)`。架构代码是同进程执行的受信任 Python。通过相对导入组织本地模块，Trellis 依赖限于 [公开类型](../core/architectures.py)。四个方法均可选，每次调用都可能在新对象上重新求值。

| 方法 | 输入和返回值 |
|---|---|
| `guidance(view)` | 返回可选的 `actions`、`steps`、`reply`、`wait`、`role_constraints` 和 `limits`。候选动作经权限和当前事实过滤。 |
| `decide(view, request)` | 返回 `Decision(result, operations, denial)`。`denial` 或抛出 `ValueError` 拒绝请求。`request.action` 是基础动作或 `coord:名称`，`request.params` 为只读参数。 |
| `observe(view, changes)` | 根据变更后的事实、提交前的 `view.state` 及有序的 `Change(event, details)` 返回下一份 JSON 对象。一次尝试对每个受影响实例调用一次。 |
| `acceptance(view, selection)` | 返回含可选 `gaps`、`evidence`、`versions`、`receipts` 的对象。由运行时逐项核实。 |

`Kernel` 提供操作者、实例、角色权限、宿主能力、余量、设置和私有状态。`assignments`、`artifacts`、`deliveries` 按键投影，`evidence` 按登记顺序读取。`current(refs)` 和 `version_issue(ref)` 核实版本及来源，`accepted(ref)` 核查该版本当前是否已采纳。`accepted_refs(assignment_id)` 和 `accepted_receipt(assignment_id)` 分别返回有效采纳范围和回执有效性。`valid_evidence(id)` 和 `evidence_issue(id)` 单查证据。一个视图只用于当前身份、实例和事实快照。

### 扩展动作

在声明的 `actions` 中定义每个动作的 `mode` 和可选 `params`，在身份权限中加入对应的 `coord:名称`。参数类型为 `str`、`int`、`json` 或 `flag`，可用 `required` 和 `repeat` 指定必填与多值。JSON 参数接受 `-` 读取标准输入。只读动作可通过 `coord --stage s1 名称` 查看该阶段实例快照。

```json
{
  "driver": "driver.py",
  "actions": {
    "note": {"mode": "write", "params": {"text": {"required": true}}},
    "list": {"mode": "read"}
  },
  "permissions": {"main": ["coord:note", "coord:list", "finish", "resume"]}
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

基础动作按同名权限声明，原生建议使用 `native:get`、`native:create`、`native:bind`、`native:complete`。成员获准 `use-child-outputs` 时可见直接下级已被采纳的有效版本。会话控制、撤回、采纳分别使用 `session`、`withdraw`、`handoff`。[权限与上下文](../core/access.py)

`Decision.operations` 接受一层受限操作。`GrantInputs(assignment_id, refs)` 需要 `grant-inputs` 权限，目标须为本实例已绑定的直接下级，授权者须能使用选中的版本。同名新版替换旧授权。`CloseAssignment(assignment_id, reason)` 需要 `close-assignment` 权限，主会话或直接上级按先子后父的顺序关闭在途委派。签收期间禁止关闭。宿主清理结果单独登记。

## 事务与验收

1. CLI 在进入重试循环前解析参数和标准输入。执行器加载工作项、核验身份，按操作者、原实例、动作和规范参数查询请求回执。命中后返回已有结果，新写入复查预期修订和授权。
2. 在内存草稿上计算决定、执行基础动作与受限操作。终验和阶段封存先纳入拟关闭委派。按实际变化记录版本、被替代版本、证据 ID、交接范围、授权和扩展结果。预检返回变化并丢弃草稿。
3. `exit` 核查阶段义务、移交版本及在途事项。`delivery` 核查本次签收范围。`finish` 汇总全局条件、必交名称、版本证据和签收内容。架构补充的依据仅参与验收。省略 `evidence` 时使用适用的有效证据，显式空数组选择零条。无关异常进入诊断。
4. `observe` 生成实例私有状态。切换阶段同时处理旧实例的 `sealed` 和新实例的 `activated`。加锁复查修订及已读取文件的身份，写入实例快照，原子替换 `work.json`。并发冲突重新加载求值，显式旧修订报错。
5. 文件签收分预留、复制、独占发布和签收。复制使用交付锁，发布前复查文件，签收回读目录和内容。`resume` 对账未完成操作。完成回执保存实际选择，之后可用 `status --detail` 查看 `completion`。[执行器](../core/executor.py) · [验收](../core/acceptance.py) · [存储](../core/state.py)

## 宿主与接单

宿主适配器声明 `TRELLIS_API = 4`，按需提供 `identity`、`spawn`、`control`、`native_sync`。`FEATURES` 和方法确定能力，`hosts.<名称>.available` 给出项目上限。真实宿主调用在本地提交后执行。主会话绑定创建结果，核对回执后逐版本采纳。已验证的主会话更替需要宿主为 `resume` 提供接管证明。

`Host.member_context` 与成员 CLI 共用 `task_context`。成员用委派 ID 和接单密钥独立读取任务。工作项私有目录中的 `entry.json` 保存派生材料，`work.json` 保存密钥摘要，委派重试可恢复原成员入口。首次接单可等待绑定，普通只读任务直接回复，文件任务使用实际输入和约定的输出。接入步骤见 [委派与接续](sessions.md)。

[公共指南](README.md) · [版本与交付](results.md) · [版本记录](PROGRESS.md)
