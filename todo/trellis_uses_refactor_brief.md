# Trellis 内核评审与解耦任务书：机制层 + 按 `uses` 按需挂载

**实施依据**　已完成评审，用户确认采用[修正版](USES_REVIEW.md#三、已确认的实施顺序)。下文保留原始问题和提案。修正版以四项能力为准，显式请求 ID 的重放、文件身份复查和委派关闭约束由内核保证。

> **给 Codex 的执行说明**：请先阅读第 1 节背景，基于当前仓库真实代码独立回答第 2 节的三个评审问题。**先给评审结论和修正建议，确认方向后再开始改动代码。**

---

## 1. 背景与决策动机

在对比 **Trellis**（架构 API 5 / 宿主 API 4 / 工作项格式 5）与 **Dynamic Workflow**（如 Claude Code 将循环、并发、分支写进脚本、把中间结果留在主上下文外的执行调度方式）后，得出以下判断：

1. **重叠与错位**
   - 两者只在「编排控制流」上有部分重叠。Dynamic Workflow 专注**执行调度与上下文卸载**（高效并发扇出、不污染主会话上下文）。
   - Trellis 当前实际上背着**强一致、可追溯、可验收、可接班**四层重治理语义。
   - 如果把 Trellis 用来跑纯并行批处理、一次性扫描或修复循环，会明显偏重；反过来，Dynamic Workflow 也缺材料溯源、权限隔离、证据核实和跨会话接班契约。

2. **当前 `core/` 代码审计发现（共约 2,975 行零依赖 Python 3.12）**
   这四层并不全是 `architectures` 可选的，部分策略已经焊死在内核里：
   - **强一致（硬编码）**：`core/state.py` 使用 `work.json` 单一提交点 + `fcntl.flock(LOCK_EX)` + 全局 `revision` 乐观锁；`core/executor.py` 在冲突时最多重试 10 次（第 349 行）；拿锁提交前强制调用 `work_item.artifacts.files.verify()`（`core/state.py:123`）。
   - **幂等回执（硬编码）**：`core/executor.py` 围绕 `request_id` 做历史回执去重与重放（第 255、306 行）。
   - **可验收（架构只能加严，不能绕开）**：`core/acceptance.py`（第 55–105 行）硬拦截了：
     - `phase != "exit"` 时，选中版本必须有 `evidence` 覆盖（第 92–95 行）；
     - `phase == "finish"` 时，每条 `work.criteria` 必须有当前有效证据（第 89–91 行）；
     - `phase != "delivery"` 时，只要仍有 `prepared` / `bound` 的委派或 `pending` 交付就直接拒绝结束（第 61–66 行）；
     - 配置了 `delivery_dir` 时，必须有 `signed` 状态的交付回执并通过 `verify()` 回读（第 97–105 行）。
   - **可追溯与可接班（内建于数据模型）**：版本引用、SHA-256 `digest`、`sources` 来源链、原话 `reply_id` 去重、`main_history`、`resume` 中断清理（`clean_interrupted_writes`）。

3. **核心疑问**
   按微内核「**机制归内核，策略归上层**」的原则：
   - **策略**（要不要证据覆盖、要不要版本来源链、要不要原话采纳、要不要交付签收、业务恢复语义、业务级一致性强度）应该由 `architectures` 决定；
   - **机制**（身份/权限检查、原子写防写坏 JSON、基础事务边界、插件加载、阶段切换、只读投影）才应该留在内核。
   - 目标形态：**把 `core/` 里的现有治理模块从「默认全开、关不掉」改成「内核只提供机制，架构按 `uses` 声明按需挂载」。**

---

## 2. 动代码前，请先独立评判这三个问题

请结合仓库真实代码回答，不要盲目附和上面的假设：

1. **真减负还是过度抽象？**
   把 `provenance` / `evidence` / `delivery` / `replies` / `idempotency` 拆成 `uses` 按需挂载后，会让 `core/executor.py` 和 `core/state.py` 变得更干净，还是会引入大量 `if uses` 分支导致复杂度翻倍？有没有哪一项**必须**留在内核（否则会导致真实并发/崩溃 bug 或复杂度外溢到每个架构）？

2. **与 Dynamic Workflow 的定位边界**
   拆完之后，Trellis 内核最不可替代的价值到底是什么？还是说应该干脆认下「Trellis 就是强治理微内核」，不要去追极简裸奔，轻活直接交给宿主 / Dynamic Workflow？

3. **方案修正与第一刀**
   如果赞成拆分，请指出第 3、4 节任务规格里**不合理、耦合太死或漏掉边界**的地方，并给出你认为风险最低、收益最高的**第一刀**。

---

## 3. 目标规格：机制层 + 按 `uses` 按需挂载

默认只维护当前版本（直接演进契约，不写旧格式兼容层）。

### 3.1 保留在内核的最小机制（不可关闭）
- **身份与权限**：`actor` / `identity` 校验、`permissions` 判定（含 `coord:*`）。
- **原子提交与基础并发安全**：`work.json` 唯一提交点、`flock(LOCK_EX)`、临时文件原子替换、中断残留清理、基本的 `revision` 防写坏。
- **插件与阶段生命周期**：`architecture.json` 声明加载、`Driver` 四方法（`guidance` / `decide` / `observe` / `acceptance`）、`coord:` 扩展动作统一入口、`transition` 阶段切换。
- **只读事实投影**：`core/policy.py` 的 `freeze()` / `MappingProxyType` / `redirect_stdout` / 惰性 `Index`。

### 3.2 拆为按 `uses` 按需开启的能力模块

在 `architecture.json` 中新增可选字段 `"uses"`（字符串列表，默认 `[]`，未知项抛 `CatalogError`），并在 `new_stage()` 时固化到 stage 快照中：

| 能力名 | 控制的现有模块 / 行为 | 未开启时的默认行为 |
| --- | --- | --- |
| `provenance` | `core/artifacts.py`、`core/facts.py`（版本引用、SHA-256 `digest`、`sources` 链、`artifacts.files.verify()`） | 不强制计算 SHA-256 指纹，不阻断缺少 `sources` 的登记，提交锁内跳过全量文件指纹复核 |
| `evidence` | `core/acceptance.py`、`core/registration.py`（证据登记与覆盖检查） | `finish` / `exit` 不强制要求每条 `criteria` 或每个版本都有 `evidence`；架构仍可在 `acceptance()` 中自行返回 `gaps` |
| `delivery` | `core/delivery.py`（`delivery_dir` staging 拷贝、回执签收、回读 `verify()`） | 拒绝 `deliver` 动作，终验不强制要求 signed delivery receipt |
| `replies` | `core/replies.py`（原始回复 `reply_id` 去重、来源标记、显式 `handoff` 采纳） | 允许直接结束或推进，不强绑原话采纳与 `late-reply` 归档流程 |
| `idempotency` | `core/executor.py` 的 `request_id` 回执重放（`requests` / `member_requests`） | 不强制要求写请求带 `request_id`，不做历史回执去重重放 |

### 3.3 声明期依赖与一致性校验（`cli/models.py`）
- `delivery` 依赖 `provenance`；声明了 `delivery` 却未声明 `provenance` 时抛 `CatalogError`。
- 若 `permissions` 中声明了某个未开启能力对应的动作权限（例如未开 `delivery` 却声明 `deliver`，未开 `evidence` 却声明 `evidence`，未开 `replies` 却声明 `receive` / `handoff`），加载时直接报错，避免静默失效。

---

## 4. 文件级改造清单

1. **`cli/models.py`**
   - 在 `Architecture.__init__` 的允许字段集合中加入 `"uses"`。
   - 校验能力名枚举、依赖关系，以及 `permissions` 与 `uses` 的一致性。

2. **`core/state.py`**
   - `new_stage()` 持久化 `"uses": list(model.uses)`。
   - `Store.locked()` 仅在当前 stage 开启 `provenance` 时调用 `work_item.artifacts.files.verify()`。

3. **`core/acceptance.py`**
   - 将内核中对 `evidence` / `delivery` / 在途委派的无条件硬拦截改为按 `uses` 门控：
     - 未开 `evidence`：跳过 `work.criteria` 证据覆盖和版本证据覆盖检查；
     - 未开 `delivery`：跳过 `signed delivery receipt` 与 `verify()` 检查；
     - 保留 `work item is {status}`、`duplicate selected version` 和架构 `acceptance()` 返回的 `gaps` / `versions` / `receipts`。
   - 对于「是否允许在仍有 `prepared` / `bound` 委派时结束」，允许架构通过声明或 `acceptance()` 控制，不再无条件写死。

4. **`core/executor.py`**
   - `evaluate()` / `commit()` 仅在开启 `idempotency` 时走 `work.replay()` / `work.remember()` 和 `request_id` 校验。
   - 未开启能力对应的动作（如 `deliver`、`evidence`、`receive`）在 `authorize()` 或 `plan_request()` 中明确拒绝，并给出可读错误信息（提示在 `uses` 中声明对应能力）。

5. **`core/policy.py`**
   - `kernel_view()` 保持懒加载；未开启的能力字段返回空投影，避免无谓遍历。

6. **文档与测试**
   - 同步更新 `docs/reference/architecture.md` 和 `docs/CHANGELOG.md`。
   - 更新 `tests/catalog/` 与 `tests/scenarios/`：
     - 新增一个 `uses: []` 的极简测试架构，验证不登记 `evidence`、不算指纹、不签收 `delivery`、不传 `request_id` 也能走通 `activate -> coord/action -> finish`；
     - 保留一个全量开启 `uses: ["provenance", "evidence", "delivery", "replies", "idempotency"]` 的架构，确保 `test_transactions.py`、`test_policies.py`、`test_member_tasks.py`、`test_replies.py` 全绿；
     - 新增负向测试：未开能力却调用对应动作或声明对应权限时明确报错；`delivery` 缺少 `provenance` 时加载报错。

---

## 5. 执行纪律与验收要求

- 遵守仓库 `AGENTS.md`：
  - 开始前检查 Git 状态，大规模重构前先保留可回退基线提交。
  - 日常验证只用小任务和本地单元测试，暂不跑昂贵的真实 Codex CLI 端到端测试。
  - 每完成一个可独立验收的阶段，验证通过后主动本地提交（不推送远端）。
- 严格通过 `tests/test_layers.py` 的分层依赖检查与禁用词检查（`core/` 不能出现宿主名或具体架构名）。
- **建议分阶段推进**：
  1. 先提交评审结论与最终方案；
  2. 第一刀：`uses` 声明校验 + `acceptance.py` 门控 + 极简 `uses: []` 架构测试；
  3. 第二刀：按需门控 `idempotency`、`provenance`、`replies`、`delivery`；
  4. 收尾：全量单元测试 + 文档更新 + 汇总改动清单、测试结果与提交号。
