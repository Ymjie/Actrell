# Trellis 3.1 设计与扩展接口

## 运行时边界

Trellis 以工作项（`WorkItem`）记录预期结果、委派、交接和验收依据。宿主脚本接收命令，`cli` 组装宿主和架构加载器，核心通过注入的接口记录工作项事务。`discover` 读取声明摘要。激活后由当前架构提供角色、权限、分工规则与验收条件。[替换宿主适配器和架构的示例](../tests/test_architectures.py)

```mermaid
flowchart LR
    U[宿主主会话] --> E[宿主入口脚本]
    E --> C[通用 CLI]
    M[受委派 Agent] -->|核心命令与接单密钥| C
    U --> T[宿主工具与业务 Skill]
    C -->|生成宿主调用建议| H[宿主适配器]
    C --> A[架构加载器]
    C --> W[工作项事务]
    H -->|能力和身份报告| W
    W -->|Kernel 只读接口| D[当前阶段的驱动]
    D -->|Driver 策略决定| W
    A --> D
    W --> S[工作项文件和实例快照]
```

### 宿主

在 `hosts/<名称>/adapter.py` 声明 `TRELLIS_API = 4`。默认声明通用的 `offline` 和 `local-files`。可选的 `FEATURES` 列表及实现的方法决定支持范围。`supported` 表示适配器声明，`allowed` 表示应用项目限制后的范围。宿主决定实际原生工具是否可调用。成员直连使用本阶段保存的适配器声明及当前项目限制，切换阶段时刷新声明。

| 可选接口 | 行为 |
| --- | --- |
| `identity(env)` | 返回 `source`、`thread_id` 等线索。能证明实际身份时返回 `verified=True` 和 `session_id`。新主会话须通过 `resume` 及可信的 `takeover` 接管。可报告 `remaining_depth`、`remaining_slots` |
| `spawn(request)` | 启用 `delegation`。请求含项目、工作项 ID、委派 ID、角色和 `entry`。适配器将成员的核心命令放进原生会话调用建议，成员绑定后再取材料 |
| `control(session_id, action, message=…, timeout_ms=…)` | 启用 `control`。适配器用 `RECOVERY_ACTIONS` 声明暂停或取消期间允许的查验与回收动作 |
| `native_sync(action, objective)` | 启用 `native-sync`。由宿主执行建议，主会话绑定宿主返回的原生 ID。工作项完成后核对同一 ID 再同步 |

有专用入口的宿主在 `hosts/<名称>/entry.json` 的 `script` 字段声明脚本相对路径。通用 CLI 在加载适配器代码前读取声明，并提示调用者使用该脚本。Codex 主会话通过这个脚本接入。会话控制和实际工具权限由宿主落实。环境线索仅用于提示。接班时传入宿主实际会话清单，核查未确认者，再采纳、撤回或重派。[Codex 适配器脚本](../hosts/codex/scripts/trellis)

### 成员直连核心

准备委派时，核心创建一次独立的接单密钥，工作项状态只保存摘要。通用 CLI 返回 `member_entry`。主会话通过宿主创建成员，再以实际会话 ID 绑定。成员持 `--work`、`--as` 和 `--member-key` 直接操作核心。核心在等待绑定前核验密钥，绑定后按角色、阶段和输入授权处理动作。成员的能力取工作项保存的上限、项目限制及本轮报告的交集。

成员获准再派时也会收到 `member_entry`，控制下级时收到 `operation`。成员通过所在宿主的原生工具执行会话操作，再向核心登记实际绑定和回执。接单密钥只标识获准操作者，绑定记录用于上级核对真实会话。阻塞或取消后，成员可从工作项保存的宿主动作清单取得恢复建议。批次请求 ID 按操作者隔离，同一成员重试会取回原回执。

主会话和成员可通过 `--remaining-slots N`、`--remaining-depth N` 提供本轮已知的宿主余量。若适配器也提供该值，核心采用较低的报告值。未知余量在 `context` 中显示为空，项目人数和角色可否委派由当前架构判断。

### 协作架构

每个架构目录提供 `architecture.json`。最小声明示例如下。角色名和权限由此声明，命令按当前身份展示。`main` 是主会话的保留身份。角色指南为相对路径。

```json
{
  "schema_version": 1, "architecture_api": 4, "version": "1", "title": "编制",
  "main": "main.md", "roles": {"writer": "writer.md", "merger": "merge.md"},
  "requires": ["delegation"],
  "permissions": {
    "main": ["manage", "delegate", "bind", "control", "receive", "finish", "deliver", "transition"],
    "writer": ["publish"], "merger": ["publish"]
  }
}
```

内核在 `trellis.core.architectures` 定义公开接口。架构实现放在 `architectures/` 下，也可以通过 `.trellis/config.json` 的 `architectures` 字段指定外部目录。各目录中的架构名称须唯一。驱动用 `from .board import work` 加载本地模块，用 `from ..receipts import TeamDriver` 引用架构根目录中的共享策略。[架构接口](../core/architectures.py)

`architecture_api` 独立于宿主接口版本。加载器要求版本 4，检查驱动和相对导入模块中的 Python 导入语句，拒绝直接导入 Trellis 内部模块。架构是同进程执行的受信任 Python 代码。`discover` 仅读取声明。[加载器](../cli/drivers.py)

- `identities` 可将多个角色映射到同一权限身份。`requires` 声明宿主前提，`features` 声明支持的条件，`required_features` 声明每次必需的条件，`feature_requires` 将条件映射到宿主特性。`--require` 从加入时起贯穿工作项，`--stage-require` 只在本阶段生效。
- 可选的 `driver` 指向定义 `Implementation(Driver)` 的 Python 文件。构造函数接收配置副本。每次调用前，内核提供 `self.kernel`。`actor_id`、`identity` 和 `stage_id` 标识操作者和所选阶段。`assignments`、`artifacts`、`evidence` 和 `deliveries` 提供只读记录。`current(refs)` 核验版本及依赖，`current_evidence(criterion)` 返回该条件最新证据的有效修订号，缺失或失效时返回 `None`。[内核映射](../core/policy.py)
- `authorize(action, details)` 追加权限检查，`limits()` 和 `describe_role(role, identity)` 提供委派限制。`prepare(request)` 接收 `Assignment`，`validate(request, reply)` 另接收 `Reply`。`observe(event, details)` 处理生命周期事件。委派预览可能仅带 `preview=True`，绑定事件通过 `assignment_id` 查询委派。
- `workspace(arguments)` 和 `commands()` 分别实现 `work` 和 `coord`。`receive_outputs()` 决定成员能否使用已采纳的直接下级成果。`additional_inputs(request)` 申请追加输入，内核复查上级关系和版本授权。架构把自己的 JSON 状态写入 `self.state`，内核在同一事务中持久化工作项和架构状态。
- `acceptance(*, phase, accepted, deliver, delivery_ids)` 只读求值。`phase` 为 `exit`、`delivery` 或 `finish`，分别表示阶段封存、显式分批签收和终验。`accepted` 是已采纳委派 ID 集合，`deliver` 和 `delivery_ids` 是版本与签收 ID 元组。结果可包含 `gaps` 缺口、`evidence` 修订号、`versions` 版本、`receipts` 委派 ID 和 `close` 在途委派处置理由。内核复核引用和硬条件，批次签收时拒绝关闭委派。

例如，在声明中添加 `"driver": "driver.py"` 后，可以在驱动中要求终验前至少采纳一名编制者的交接。

```python
from trellis.core.architectures import Driver


class Implementation(Driver):
    def acceptance(self, *, phase, accepted, deliver, delivery_ids):
        if phase == "finish" and not any(
            item.id in accepted and item.stage_id == self.kernel.stage_id and item.role == "writer"
            for item in self.kernel.assignments.values()
        ):
            return {"gaps": ["本阶段需要一份已采纳的编制交接"]}
        return {}
```

两套团队架构复用[回执策略](../architectures/receipts.py)。[共享实施驱动](../architectures/shared-work/driver.py)管理工作板和成员再派。[委派实施驱动](../architectures/delegated-work/driver.py)核验交付版本的归属。

## 工作项、版本与一致性

一个工作项只有一个当前阶段。工作项保存硬条件、修订、身份历史、原始材料、成果索引、证据、决定、请求和签收。阶段固定架构名称、驱动版本、配置、选择依据和实例 ID。`transition --check` 同时核对原阶段义务、新架构能力、在途项和移交版本。提交封存原阶段，原件和明确移交的成果可在下一阶段使用。旧工作板与事实可按阶段回查。

1. 登记、交接与验收先加载工作项和架构实例快照。预检、复制、摘要和驱动求值在工作项锁 `work.lock` 外完成。读取摘要前后比对文件身份。一次校验中同一路径共用摘要，提交前复查设备、inode、大小与纳秒级修改和状态时间。
2. 锁内检查修订，落盘 `architecture/<实例>/r<修订>.json` 后原子替换 `work.json`。同一次提交保存工作项状态、驱动指针、请求回执及委派处置。`resume` 清理未引用的新实例和未提交快照。并发更新会重新载入求值，带修订条件的旧写入被拒绝。
3. 原件与输出均以 `name@version` 标识。相同名称改版要核对归属，换人授权使用 `--supersede`。`previous` 用于追溯历史，`sources` 决定递归失效。直接上级逐项采纳，证据绑定明确版本或回复。成员只看到受托输入、自己的版本和架构允许的已采纳直接下级成果。原件和成果改动会沿依赖关系传到交接、核验、证据和签收。
4. 批次按数组顺序生成版本，允许引用已生成的前项。批次、阶段切换与签收均保存请求 ID、操作者、阶段、规范参数摘要、结果与修订。重试先检查相同请求，再检查首次提交修订。宿主生成的工作文件独立于登记事务。
5. `deliver` 预留清单和同文件系统暂存目录，在交付锁下复制并核验。macOS 与 Linux 使用独占目录改名，其他 POSIX 环境用父目录锁串行化协作发布。发布后比对目录身份与清单并回读签收。中断后使用同一请求或 `resume` 继续。发现冲突时保留记录和已有文件，核实原因、处理位置后用新请求。`finish` 复查内容、证据、架构条件和签收。已完成的工作项保留原回执并报告当前差异。

[公共命令与示例](README.md) · [持久状态](../core/state.py) · [交付恢复](../core/delivery.py)
