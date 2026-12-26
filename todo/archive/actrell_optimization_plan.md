# Actrell 3.0 优化与重构方案（不兼容旧版）

放弃公共 API 1、Schema 1 应用和无状态委派的向后兼容包袱后，Actrell 可以从“增量打补丁”直接升级为更干净的 **Actrell 3.0（`actrell_api: 2`，`schema_version: 2`）**。本方案结合现有源码与 `flights` 实测轨迹（371 次 CLI 调用、39 次 `--help`、15 次 `code=2` 报错、主流程 32 分 27 秒 / 940 万输入 tokens），从**减法清退、模型重构、协议降噪、信任边界与性能**四个维度给出可直接落地的重构设计。

## 保留与打破的边界

- **继续保留**：Python 3.12 零外部依赖、POSIX 文件锁与原子落盘、0–9 层单向依赖（`tests/test_layers.py`）、Core / Host Adapter / Architecture Driver / App Contract 四层分离、锁外执行 + `operation_id` 幂等预留。
- **直接打破**：废弃公共 API 1、`goal.json` v1 格式、Schema 1 应用、无状态委派、`--goal -` stdin 状态传递，以及所有双轨兼容命令。

## 改动总览

| 阶段 | 模块/方向 | 核心变化 | 解决的根因问题 |
| --- | --- | --- | --- |
| Phase 1 | 减法清退 | 删除 Schema 1、无状态委派、`--goal -`、`list`/`run`/`command`/`assignment` 等双轨命令 | 砍掉 ~30% 兼容胶水代码，大幅降低 Agent 查 `--help` 的认知税 |
| Phase 2 | 目标与血缘模型（v2） | Goal 内支持多 Stage 切换架构；放行已验收子委派产物；支持跨 Goal `import-artifact` | 解决 `#136` 二级血缘断链、`#171` 跨目标断链与手工 `transfer.zip` |
| Phase 3 | 高密度 Agent 协议 | 批量 `add-input`/`publish`/`evidence`；自绑定消除 `bind` 竞态；内置 `finish --export-to`；路径与命名宽容化 | 砍掉 60%+ 机械 CLI 轮次、消除 2 分 07 秒“复制子会话”与绝大多数 `code=2` 报错 |
| Phase 4 | 硬信任边界与性能 | `grant-input` 分阶段复核授权；宿主线程 ID 自动校验/反查 `--as`；`fingerprint` 进程内缓存 + `stat` 快检 | 把“先盲算后看成品”和角色隔离做成硬约束；消除大文件几十倍重复哈希 |

---

## Phase 1：先做减法，彻底清退历史双轨

当前 CLI 同时背着“旧任务/无状态委派”和“持久 Goal/能力契约”两套体系，这是模型在实测中打了 39 次 `--help`（占比 10.5%）的重要诱因。放弃兼容后，第一时间删除以下历史代码：

| 清退项 | 涉及文件 | 替代方式 |
| --- | --- | --- |
| Schema 1 应用与 `legacy_settings` | `application.py`、`registry.py`、`project.py`、`app_contract.py` | 统一只支持 Schema 2（显式模块 + `capabilities/public.json` + `bindings.json`） |
| 无状态委派（`assignment`、`--goal -` stdin 状态传递） | `cli/tasks.py`、`coordination.py`、`goals/state.py` | 一切工作皆持久 Goal；轻量单人任务直接使用 `solo` 架构 |
| 旧任务命令 `list`、`run`、`command` 与 `--app` 运行路径 | `cli/__init__.py`、`cli/tasks.py`、`cli/goal.py` | 统一收口为 `discover` / `describe` / `invoke` / `coord`；应用开发检查仅保留 `init-app` 与 `check` |
| 双参数 `--architecture` / `--user-architecture` | `cli/goal.py`、`goals/state.py` | 合并为单一 `--architecture <id>`，由 `--by user\|model`（可选）记录来源 |

清退后，Agent 面对的是一套**唯一入口、无同义词命令**的精简 CLI。

---

## Phase 2：重构 Goal 与血缘模型（`schema_version: 2`）

### 1. Goal 内原生支持多 Stage 与架构切换

**痛点**：`flights` 实测中从 `shared-work` 核算切到 `delegated-work` 签发，因为架构绑死在单个 Goal 上，被迫新建 Goal 并把 20 个文件打包成 `transfer.zip`，血缘图直接断裂。

**v2 数据结构**：将单架构字段 `architecture` 升级为 `stages` 列表 + `current_stage` 指针：

```json
{
  "schema_version": 2,
  "goal_id": "g-462826e8...",
  "revision": 87,
  "status": "active",
  "current_stage": 1,
  "stages": [
    {
      "stage": 0,
      "name": "analysis",
      "architecture": {"id": "shared-work", "version": "2.0", "instance_id": "org-aaa"},
      "status": "sealed",
      "features": ["delegation"]
    },
    {
      "stage": 1,
      "name": "signoff",
      "architecture": {"id": "delegated-work", "version": "2.0", "instance_id": "org-bbb"},
      "status": "active",
      "features": ["delegation", "independent-review"]
    }
  ]
}
```

**新增命令 `transition`**：
```sh
bin/actrell --host codex --goal "$G" transition \
  --architecture delegated-work \
  --require delegation --require independent-review \
  --name signoff
```
- 切换前自动校验当前 Stage 无 `pending_assignments`、无 `pending_operations`、无未解决工作板异议。
- 封存旧 Stage（`status="sealed"`），保留其 `architecture/<instance_id>/` 目录为只读历史。
- 新 Stage 直接继承同一个 `artifacts` 仓库与版本血缘，`a@2`/`b@2` 无缝延续，无需重复 `add-input` 或打 `transfer.zip`。

### 2. 修复多级委派血缘断口

在 `goals/state.py` 的 `Goal.artifact()` 中，成员可见的产物集合定义为：

1. 上级授权给自己的 `assignment["inputs"]`；
2. 自己发布的产物（`item["actor"] == self.actor["id"]`）；
3. **自己直接下级且已验收通过的产物**（`item["actor"] in accepted_children`）。

其中 `accepted_children` 必须同时满足：`parent == self.actor["id"]`、`status == "returned"`、`verdict == "accepted"`、输入未过期且 `receipt_valid`。由此彻底修复 `#136`（一级成员无法 `--source fleet@1`）的血缘缺口。

### 3. 一等公民跨 Goal 产物导入（`import-artifact`）

面向真正需要跨 Goal 复用的场景（例如 `replay` 接班验收），新增 `import-artifact`：

```sh
bin/actrell --host codex --goal "$G_REPLAY" import-artifact \
  --from-goal "$G_MAIN" --ref analysis@1 --ref ranks@2
```

- 只读校验源 Goal 的 `status == "complete"` 与目标文件当前 SHA-256。
- 在当前 Goal 的 `artifacts` 中记录一等公民来源字段：
  ```json
  "origin": {"goal_id": "g-...", "ref": "analysis@1", "digest": "e6f51d..."}
  ```
- 原生支持重复 `--ref` 一次导入多个产物。

---

## Phase 3：面向 Agent 的高密度协议设计

### 4. `add-input` / `publish` / `evidence` 原生批量与原子事务

实测 371 次 CLI 调用中，这三类单条登记合计 134 次（占 36%）。v2 直接将三者统一为支持单条或 `--batch -`（JSON stdin）的事务接口：

```sh
bin/actrell --host codex --goal "$G" publish --batch - <<'EOF'
[
  {"name": "ranks", "path": "ranks.csv", "format": "csv/v1", "sources": ["analysis@1", "flights@1"]},
  {"name": "stations", "path": "stations.csv", "format": "csv/v1", "sources": ["ranks@1", "analysis@1"]}
]
EOF
```

- 单次加锁、单次 `write_json`、单次递增 `revision`。
- 支持批内链式依赖（后一项可引用前一项新生成的 `ref`），任意一项校验失败则整批回滚并精准报出失败下标。

### 5. 消除 `delegate -> bind` 竞态与成员视野盲区

- **消除绑定竞态**：
  - `context` 默认内置短退避等待（如 `--wait-bind 15`，释放锁轮询 0.25s → 0.5s → 1s），父会话执行 `bind` 后子会话自动放行，彻底消除 `#27/#180` 撞墙和父会话补发“已绑定请继续”的 8 轮冗余消息。
  - 若宿主提供线程环境变量（见下文第 8 节），进一步支持在 `delegate` 返回一次性 `bind_token`，子会话首次 `context --bind-token <tok>` 自动完成绑定并登记线程 ID，把 `delegate → spawn → bind → message → context` 五步压成两步。
- **成员视野对齐**：
  - `Goal.context()` 直接携带 `produced`（成员自己及已验收直接下级的产物索引）。
  - 放开成员调用 `artifacts`，按权限裁剪返回可见子集（不再直接报 `use context for this assignment`）。
  - 统一 `coord` 报错引导：若误把架构命令（如 `facts`）当顶层命令调用，直接提示 `use 'coord facts ...'`。

### 6. 路径解析宽容化与产物命名放宽

- **产物命名解耦**：`declarations.py` 拆分为 `CAPABILITY_ID_RE`（能力/应用 ID 保持 kebab-case）与 `ARTIFACT_NAME_RE = ^[a-z0-9]+(?:[-_][a-z0-9]+)*$`（产物名允许下划线，避免 `missing_script`、`fleet_script` 反复撞错），并在报错里直接输出允许格式和示例。
- **路径基准自适应**：`output_path()` 与 `handoff --artifact` 同时检查 `root / raw` 与 `project_root / raw`（以及绝对路径），只要最终 `resolve()` 落在允许的 `root` 内且不在 `.actrell/` 下即接受，根治 `#105/#321` 的双层路径拼接错误。

### 7. 内置确定性交付导出（`finish --export-to`）

在 `finish` 门禁全部通过后，框架直接执行确定性落盘，不再需要为了把 13 个已复核文件 `cp` 到 `delivery/` 而额外启动一个耗时 2 分 07 秒的 LLM 子会话：

```sh
bin/actrell --host codex --goal "$G" finish \
  --deliver book@1 --deliver brief@1 --deliver analysis@1 \
  --export-to delivery/
```

- 二进制原样复制到临时文件后原子 `os.replace`，默认拒绝覆盖已有文件（除非显式 `--overwrite`）。
- 落盘后重算目标文件 SHA-256，与 `goal.json` 核对一致后写入 `delivered_to` 与 `.actrell/goals/<id>/delivery.json` 签收清单。
- `--check` 模式下同步预检目标目录可写性与文件名冲突，但不写磁盘。

---

## Phase 4：硬信任边界与大文件性能

### 8. 独立复核分阶段授权（`grant-input`）

将“独立复核者先仅看原件盲算，再看成品核验”从 prompt 约束升级为框架级状态机强制：

```sh
# 阶段一：只给原件
bin/actrell --host codex --goal "$G" delegate reviewer \
  --input flights@1 --input airlines@1 ...

# 复核者回报盲算并由主会话 decide 记录后（revision R1）
# 阶段二：解锁成品（revision R2 > R1）
bin/actrell --host codex --goal "$G" grant-input \
  --assignment "$REVIEWER_ID" \
  --input book@1 --input brief@1 --input analysis@1
```

- 仅允许对 `status == "bound"` 的委派追加有效 `ref`，追加记录写入修订日志。
- 审计时只需比对 `decide`（盲算报数）与 `grant-input`（解锁成品）的修订号顺序，即可机器验证盲算独立性。

### 9. 宿主线程标识强绑定与自动防越权

在 `hosts/<host>/adapter.py` 中提供纯函数接口 `current_thread(env: Mapping[str, str]) -> str | None`（Codex 读取 `CODEX_THREAD_ID`，不导入框架任何模块）：

- `activate` 记录 `main_thread`；`bind` / 自绑定记录每个委派的 `thread_id`。
- 每次 CLI 调用时若检测到宿主线程 ID：
  1. **防越权**：已登记为子委派的线程若漏传 `--as`，直接拒绝以 `main` 身份执行；传入他人 `--as` 也直接拒绝。
  2. **自动推断（可选）**：当线程 ID 唯一匹配某个活跃委派且未显式传 `--as` 时，可直接报错提示精确的 `--as <id>`，或在配置开启 `auto_actor=true` 时自动映射，彻底免去子会话每次手拼 `--as`。
- 无线程环境变量（本地单测、手工终端）时自动跳过该校验。

### 10. 大文件 `fingerprint()` 进程内缓存与 `stat` 快检

针对几十 MB 乃至 GB 级输入文件（如 `flights.csv`）在 `diagnose()` / `finish()` 中被重复读盘哈希几十次的问题：

1. **进程内缓存**：`Goal` 实例维护 `self._digest_cache: dict[Path, str]`，所有 `stale()`、`receipt_valid()`、`diagnose()`、`finish()` 共享同一份进程内缓存，单次调用内每个文件最多哈希一次。
2. **元数据快检**：`goal.json` v2 的每条 artifact 默认持久化 `"stat": [size, mtime_ns]`。
   - `status`、`context`、`artifacts` 等只读查询：默认比对 `(size, mtime_ns)`，一致则跳过读盘；不一致时自动触发全量 SHA-256 确认。
   - `finish`、`handoff`、`publish`、`invoke`、`transition`、`import-artifact` 等关键写入/验收节点：强制 `strict=True` 全量 SHA-256，防篡改语义零妥协。

---

## 推荐实施顺序与验收标准

1. **PR 1（减法清退 + v2 骨架）**：删掉 Schema 1、无状态委派、`cli/tasks.py` 双轨命令，升级 `schema_version: 2` 与 `actrell_api: 2`，更新 `tests/test_layers.py` 和精简后的 `tests/test_goals.py`。
2. **PR 2（血缘与性能）**：落地多 Stage `transition`、`Goal.artifact()` 放行已验收子委派、`import-artifact`、以及 `fingerprint` 进程内缓存 + `stat` 快检。
3. **PR 3（Agent DX 与确定性交付）**：落地 `--batch` 事务接口、`context` 等待/自绑定、成员 `produced` 与受限 `artifacts`、路径/命名宽容化、以及 `finish --export-to`。
4. **PR 4（硬信任边界）**：落地 `grant-input` 分阶段复核授权与 `current_thread()` 防越权校验，同步精简 `hosts/codex/SKILL.md` 与 `DESIGN.md`。

**端到端验收指标**（用同一份 `flights` 题面重跑对照）：
- 全流程 CLI 总调用次数从 371 次降至 150 次以内；
- `--help` 占比从 10.5% 降至 3% 以下，`code=2` 机械报错趋近于 0；
- 核算到签发在单个 Goal 内通过 `transition` 完成，不再出现 `transfer.zip`；
- 最终交付通过 `finish --export-to delivery/` 瞬间完成，消除 2 分钟的复制专用子会话。
