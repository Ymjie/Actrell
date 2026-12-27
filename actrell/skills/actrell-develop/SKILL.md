---
name: actrell-develop
description: 开发 Actrell Python 架构包，实现动态菜单、多对象任务、局部引用、确定性复算、私有数据和中断恢复。
---

# Python 架构接口

## 输入与输出

开发或修订架构时查[架构设计](../actrell-design/SKILL.md)，对照[声明模板](../actrell-design/SKILL.md#当场生成)确定需要编程的约束。宿主保留解释和判断，程序负责可复算条件。由 config 的 home 定位 architectures/<名称>/。保留 ARCHITECTURE.md，选择 architecture.py 或 architecture/__init__.py，包内相对导入。按需提供 references/ 和 requirements.txt。[包布局与授权](../../references/authoring.md)

## 函数契约

只实现需要的同步单参数函数。每次调用可重新加载模块。返回有限 JSON 数据，缺省对象可返回 {}。定义流程时由声明统一提供操作字段和状态转换。

| 函数 | 输入时点 | 输出与副作用 |
| --- | --- | --- |
| initialize(ctx) | 新实例，已校验 inputs | 初始化 ctx.state 或实例数据 |
| tasks(ctx) | 初始化后及业务提交后，actor、task 为空 | 返回任务名到当前唯一业务键数组，[] 关闭该类，省略沿用单任务 |
| observe(ctx) | 读视图或提交前 | 只读。返回业务事实及可选 actions、can_finish、intelligence、signals，局部查询按 ref 响应 |
| act(ctx) | 业务或维护操作已通过表单校验 | 以 action、values 执行单次事务，更新 state，返回简短结果对象 |
| evaluate(ctx) | 观察或交付检查 | 只读。返回具体缺口字符串数组，空数组通过。is_delivery 为真时复核完整交付 values |
| maintenance(ctx) | 查询维护能力 | 只读。返回维护操作到字段规格的映射，提交经 act 执行 |

## 上下文与不变量

- 实例事实用 ctx.instance_id、inputs、definition、phase、revision、records、delivery。mode 为 live、trial 或 preview。ctx.state 在 initialize 和 act 中可写。ctx.data_dir 持久保存实例私有数据。
- 没有 flow 时 observe.actions 映射操作名到[字段规格](../../references/contracts.md)。存在 flow 时省略 actions 开放当前声明菜单，返回子集时每项值为 {}。can_finish=false 关闭当前封存，evaluate 给出缺口。ctx.phase 是转换前状态。声明了 act 时每个流程业务操作都会调用它。
- 固定问题和原则写入定义的 intelligence。observe 只为当前可用操作补充变化的字段，如 context。动态新增问题须给出 purpose。[智能行为](../../references/authoring.md#智能行为)
- 查询按 ctx.ref、since、offset、limit 分页。固定局部 context，references=true 时在事务内用 ctx.resolve 校验实际选择和版本，保留引用依据。消息中标明哪些依赖失效。[对象引用](../../references/authoring.md#组合提交与引用)
- 并行工作按[任务键](../../references/participation.md#动态任务)生成，键由业务对象和轮次决定。ctx.tasks 为全量副本，按 ctx.actor、ctx.task 取已核验主体、业务键与领取批次。在事务内重新核实业务对象的可用性。

## 事务与恢复

1. 只读、导入、预演避免外部写入。维护操作采用独立名称，避开保留和受保护操作。正式写入核实最高所需身份，封存后只读。
2. 需要私有 SQLite 时使用[事务与分页助手](../../references/authoring.md#私有-sqlite)。自管数据库先用 ctx.request_id 查询原结果，重放还原对应 state。首次提交在同一事务保存业务变化与回执。允许单个业务动作一次提交同层多项成果。
3. 确认尚未提交时用 actrell.InvalidRequest 报出条件、field 和 rule_id，补正说明见[架构指引](../../references/guidance.md)。提交结果未知时保留异常供[中断恢复](../../references/recovery.md#先判断写入是否生效)。
4. 验证预演、错误交付、相关依据变化、无关分支继续、领取转交、中断与重放。交付原文、程序与场景，按[编译流程](../actrell-compile/SKILL.md#状态转换)取新版本。
