# Trellis 3.1 设计与扩展接口

## 运行时边界

Trellis 管理 Agent 协作的目标、委派、交接和依据。宿主脚本接收命令，`cli` 组装宿主和架构加载器，核心通过注入的接口记录目标事务。`discover` 读取声明摘要。激活后由当前架构提供角色、权限、分工规则与验收条件。[替换两类插件的示例](../tests/test_plugins.py)

```mermaid
flowchart LR
    U[宿主主会话] --> E[宿主入口脚本]
    E --> C[通用 CLI]
    M[受委派 Agent] -->|核心命令与接单密钥| C
    U --> T[宿主工具与业务 Skill]
    C -->|生成宿主调用建议| H[宿主适配器]
    C --> A[架构加载器]
    C --> G[目标事务]
    H -->|能力和身份报告| G
    G -->|协作事实快照与核心校验| D[当前阶段的驱动]
    A --> D
    G --> S[目标文件和实例快照]
```

### 宿主

在 `hosts/<名称>/adapter.py` 声明 `TRELLIS_API = 3`。默认声明通用的 `offline` 和 `local-files`。可选的 `FEATURES` 列表及实现的方法决定支持范围。`supported` 表示适配器声明，`allowed` 表示应用项目限制后的范围。宿主决定实际原生工具是否可调用。成员直连使用本阶段保存的适配器声明及当前项目限制，切换阶段时刷新声明。API 2 适配器仍可装载，委派请求同时提供旧 ID 键。

| 可选接口 | 行为 |
| --- | --- |
| `identity(env)` | 返回 `source`、`thread_id` 等线索。能证明实际身份时返回 `verified=True` 和 `session_id`。新主会话须通过 `resume` 及可信的 `takeover` 接管。可报告 `remaining_depth`、`remaining_slots` |
| `spawn(request)` | 启用 `delegation`。请求含项目、目标、委派、角色和 `entry`。适配器将成员的核心命令放进原生会话调用建议，成员绑定后再取材料 |
| `control(session_id, action, message=…, timeout_ms=…)` | 启用 `control`。适配器用 `RECOVERY_ACTIONS` 声明暂停或取消期间允许的查验与回收动作 |
| `native_goal(action, objective)` | 启用 `native-goal`。由宿主执行建议，主会话绑定真实目标 ID。本地结束后核对同一 ID 再同步 |

有专用入口的宿主在 `hosts/<名称>/entry.json` 的 `script` 字段声明脚本相对路径。通用 CLI 在加载适配器代码前读取声明，并提示调用者使用该脚本。Codex 主会话通过这个脚本接入。会话控制和实际工具权限由宿主落实。环境线索仅用于提示。接班时传入宿主实际会话清单，核查未确认者，再采纳、撤回或重派。[Codex 适配器脚本](../hosts/codex/scripts/trellis)

### 成员直连核心

准备委派时，核心创建一次独立的接单密钥，目标状态只保存摘要。通用 CLI 返回 `member_entry`。主会话通过宿主创建成员，再以实际会话 ID 绑定。成员持 `--work`、`--as` 和 `--member-key` 直接操作核心。核心在等待绑定前核验密钥，绑定后按角色、阶段和输入授权处理动作。成员的能力取目标保存的上限、项目限制及本轮报告的交集。

成员获准再派时也会收到 `member_entry`，控制下级时收到 `operation`。成员通过所在宿主的原生工具执行会话操作，再向核心登记实际绑定和回执。接单密钥只标识获准操作者，绑定记录用于上级核对真实会话。阻塞或取消后，成员可从目标保存的宿主动作清单取得恢复建议。批次请求 ID 按操作者隔离，同一成员重试会取回原回执。

主会话和成员可通过 `--remaining-slots N`、`--remaining-depth N` 提供本轮已知的宿主余量。若适配器也提供该值，核心采用较低的报告值。未知余量在 `context` 中显示为空，项目人数和角色可否委派由当前架构判断。

### 协作架构

每个架构目录提供 `architecture.json`。最小声明示例如下。角色名和权限由此声明，命令按当前身份展示。`main` 是主会话的保留身份。角色指南为相对路径。

```json
{
  "schema_version": 1, "trellis_api": 3, "version": "1", "title": "编制",
  "main": "main.md", "roles": {"writer": "writer.md", "merger": "merge.md"},
  "requires": ["delegation"],
  "permissions": {
    "main": ["manage", "delegate", "bind", "control", "receive", "finish", "deliver", "transition"],
    "writer": ["publish"], "merger": ["publish"]
  }
}
```

- `identities` 可将多个角色映射到同一权限身份。`requires` 是宿主前提，`features` 列出支持的工作条件，`required_features` 表示每次采用此架构必需的条件。`feature_requires` 将条件映射到宿主特性。条件的具体履行方式由架构定义。`--require` 从加入时起贯穿目标，`--stage-require` 随本阶段封存，在 `exit_gaps` 核验。
- 可选 `driver` 指向继承 `trellis.plugins.Driver` 的 `Implementation`。插件也可从 `trellis.plugins` 导入 `read_json` 和 `write_json`。声明解析和动态装载位于 `cli/models.py`。构造时取得配置副本。驱动读取独立的协作事实快照 `goal`、当前操作者 `actor_id`，并用 `current(refs)` 检查版本有效性。策略状态写入 JSON 兼容的 `state`，由核心随目标事务持久化。宿主适配器对象、接单密钥摘要和请求账本由核心与装配层管理。
- `authorize` 限定动作和委派关系，`limits` 给出当前上限，`describe_role` 提示角色限制，`prepare` 返回交接要求，`validate` 检查回复，`observe` 处理生命周期事件。委派预览可能仅带 `preview=True`。签收和终验的 `deliver` 参数提供解析后的版本列表，包括从签收 ID 取得的版本。`receive_outputs` 决定成员可否引用直接下级明确采纳的版本。`workspace` 和 `commands` 分别提供 `work` 和 `coord`。由 `additional_inputs` 提交追加输入，核心核对直接上级和引用授权。
- `exit_gaps` 检查封存条件，`gaps` 核对终验条件。返回未满足项，核心合并通用缺口。`current_evidence(item)` 复用核心的证据有效性校验。两套团队架构复用[可选回执策略](../architectures/receipts.py)，纯判断复核按条件关联证据修订。[共享实施驱动](../architectures/shared-work/driver.py)另管工作板和成员再派。[委派实施驱动](../architectures/delegated-work/driver.py)要求交付版本属于当前阶段已采纳的实施成员。
- `acceptance(goal, accepted, deliver, *, phase, delivery_ids)` 接收当前协作快照、已采纳委派、实际引用和签收 ID。阶段 `phase` 为 `finish`、`exit` 或 `delivery`，分别对应关单、阶段封存及显式分批签收。可返回 `gaps`、`evidence` 修订列表、`versions` 接受的成果引用、`receipts` 已采纳委派列表，以及 `close`（在途委派到处置理由的映射）。求值只读。内核复查指定证据和回执、工作项硬条件、交付版本和仍在途的委派。默认用原有驱动缺口规则，批次签收不能关闭委派。API 2 架构在事实快照中也能读取旧 ID 键。

## 目标、版本与一致性

一个目标只有一个当前阶段。目标保存硬条件、修订、身份历史、原始材料、成果索引、证据、决定、请求和签收。阶段固定架构名称、驱动版本、配置、选择依据和实例 ID。`transition --check` 同时核对原阶段义务、新架构能力、在途项和移交版本。提交封存原阶段，原件和明确移交的成果可在下一阶段使用。旧工作板与事实可按阶段回查。

1. 登记、交接与验收先加载目标和实例快照。预检、复制、摘要和驱动求值在目标锁外完成。读取摘要前后比对文件身份。一次校验中同一路径共用摘要，提交前复查设备、inode、大小与纳秒级修改和状态时间。
2. 锁内检查修订，落盘 `architecture/<实例>/r<修订>.json` 后原子替换 `work.json`。同一次提交保存工作项状态、驱动指针、请求回执及委派处置。`resume` 清理未引用的新实例和未提交快照。并发更新会重新载入求值，带修订条件的旧写入被拒绝。
3. 原件与输出均以 `name@version` 标识。相同名称改版要核对归属，换人授权使用 `--supersede`。`previous` 用于追溯历史，`sources` 决定递归失效。直接上级逐项采纳，证据绑定明确版本或回复。成员只看到受托输入、自己的版本和架构允许的已采纳直接下级成果。原件和成果改动会沿依赖关系传到交接、核验、证据和签收。
4. 批次按数组顺序生成版本，允许引用已生成的前项。批次、阶段切换与签收均保存请求 ID、操作者、阶段、规范参数摘要、结果与修订。重试先检查相同请求，再检查首次提交修订。宿主生成的工作文件独立于登记事务。
5. `deliver` 预留清单和同文件系统暂存目录，在交付锁下复制并核验。macOS 与 Linux 使用独占目录改名，其他 POSIX 环境用父目录锁串行化协作发布。发布后比对目录身份与清单并回读签收。中断后使用同一请求或 `resume` 继续。发现冲突时保留记录和已有文件，核实原因、处理位置后用新请求。`finish` 复查内容、证据、架构条件和签收。已完成目标保留原回执并报告当前差异。

[公共命令与示例](README.md) · [持久状态](../core/state.py) · [交付恢复](../core/delivery.py) · [开发约定](../CLAUDE.md)
