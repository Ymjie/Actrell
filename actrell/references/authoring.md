# 编写架构

生成或修订时查[架构设计](../skills/actrell-design/SKILL.md)，逐项考虑声明和程序的全部能力。目标、智能判断、字段、流程、协作和交付可以组合成[项目定义](cli.md#项目架构)。需要发布、开发程序或从独立原文核对时，按以下方式编写架构包。

在用户目录 ~/.actrell/architectures/名称/ 下写 ARCHITECTURE.md，明确使命、自由度和验收标准。ACTRELL_HOME 可以替换用户目录。发布的 [DEFINITION.json](compilation.md) 配套 reviews/。可附 guidance/、architecture.py 或含 __init__.py 的 architecture/、references/ 下的 Markdown 和 requirements.txt。单文件与包入口二选一。额外依赖由架构作者列明，在运行时解释器环境中安装。

RUN architectures NAME 显示路径、代码清单、依赖、内容版本和授权状态。Python 在宿主进程运行，可使用该进程的权限。trust 只记录名称与内容版本的执行授权，进程隔离和沙箱由部署环境提供。用户审核后以 RUN trust 库名/名称 --version VERSION 授权，撤销时附 --revoke。发现只读文件。原文、代码、资料或依赖变化会形成新版本。同一契约的实例继续使用启动快照及对应版本授权。

## 业务契约

架构描述目标、事实、可用行为、判断原则和完成依据。字段 description 表达业务含义，enum 表达有限选项。拒绝原因说明违反的业务条件。长材料可以引用，修改过的材料有版本。检查这些语义时，设想换用另一种交互方式，业务规则与判断依据仍应成立。宿主命令、操作底稿、摘要、分页提示和填表纠错由 Actrell 的交互层负责。

## 智能行为

宿主大模型在两次调用之间调查、推理、选操作。只有 goal 的 JSON 也由宿主决定何时记录和交付。rules 写整件委托的原则。需要把具体问题交给某一步判断时，在定义的 intelligence 中按操作名声明。项目 JSON 直接写在顶层，架构包导出后位于 DEFINITION.json 的 definition.intelligence。

例如下面的纯 JSON 定义让宿主判断证据是否足够。即使 finish 已经可用，宿主仍可以选择 record 保存现有材料，待补齐后再提交简报。

~~~json
{
  "goal": "围绕委托主题形成有据可查的调研简报",
  "intelligence": {
    "finish": {
      "purpose": "所有必答问题都已回答且有可查出处，可以正式交付简报了吗？",
      "criteria": ["逐项核实结论和出处。仍有缺项时保存现有依据和待查问题，等材料补齐后再交付。"]
    }
  }
}
~~~

操作可用时，回执 actions 中的同名项给出 purpose 和 criteria。context 可附 JSON 材料或引用，independent=true 表示需要独立复核。宿主按 fields 提交实际结果。内核校验操作、字段和所见依据，业务结论由宿主核实。要强制先后次序和分支，用 [flow](compilation.md#声明)。

固定问题和原则写入声明。材料随实例变化时，Python 的 observe(ctx) 可以只补同名操作的 context，例如 `{"intelligence":{"finish":{"context":ctx.records}}}`。动态字段逐项覆盖静态字段，只能指向当次可用操作。合并后的每项必须有非空 purpose。由程序临时生成的新问题在 observe 中提供 purpose。

每个独立问题用一个操作名。context 只放与本次判断相关的材料及版本，较长材料提供可读引用。运行时核对问题、上下文和字段规格，省略 context 时绑定整个实例修订。finish 始终要求当前修订的视图。独立性和必要条件由架构结合实际经办记录校验。

## 可选 Python 接口

只导出需要的同步单参数函数。参数 ctx 的类型为 `actrell.extensions.Context`。每次调用从快照加载模块，包内使用相对导入。声明操作的字段见[数据契约](contracts.md)。

~~~python
def initialize(ctx):
    ctx.state["notes"] = []

def observe(ctx):
    return {"count": len(ctx.state["notes"]),
            "actions": {"note": {"text": {"type": "string", "minLength": 1}}}}

def act(ctx):
    ctx.state["notes"].append(ctx.values["text"])
    return {"saved": len(ctx.state["notes"])}

def evaluate(ctx):
    return [] if ctx.state["notes"] else ["还缺一条笔记"]
~~~

- initialize 在新实例中执行。act 接收 ctx.action 和校验过的 ctx.values。两者可以修改 ctx.state，操作返回简短 JSON 对象。业务拒绝在提交前抛出 actrell.InvalidRequest(message, field=字段名, rule_id=规则编号)。按信号触发提示见[架构指引](guidance.md)。
- observe 返回业务状态的 JSON 对象，actions 将当前可用操作名映射到字段规格。使用 ctx.ref、since、offset、limit 实现局部查询。设置 can_finish=false 表达暂时无法交付，同时在 evaluate 返回待解决的缺口。保留操作名 record、finish、retry。架构可以引用自己的 references/ 下的资料。
- evaluate 返回当前缺口字符串数组。ctx.is_delivery 为真时，ctx.values 是待核实的交付内容。observe 和 evaluate 读取状态副本，保持无副作用。
- ctx.instance_id、inputs、definition、records、revision 提供实例事实。封存后按引用查询时，ctx.delivery 提供正式成果副本，办理中为 None。records 是独立的开放记录，严控数据的架构可设 records=false。

字段契约校验类型和取值范围。可确定计算的业务条件由 evaluate 复算。返回缺口会拒绝本次封存，宿主可按反馈修订。

## 参与者与任务

启用 [participation](participation.md) 时，可通过 ctx.actor、ctx.task、ctx.tasks 核对提交者、当前领取及各项任务。所有数据均为当前事实的副本。按需提供 tasks(ctx) 动态产生多项并行工作。程序在 act 里核对实际提交对象与当前领取的对应关系。

## 组合提交与引用

一次 act 可以接收多项业务变化。按原文区分判断和待核实的初步结果。阶段成果可作为操作返回值中的 stage 写入实例事件，包含结论、条件、所用材料及未解决事项。架构跟踪它们的有效性，observe 提供当前成果和历史查询，evaluate 单独核实正式交付。

动态选择对象时，在 intelligence 的对应问题声明 references=true 和稳定的局部 context。用 `from actrell.extensions import Reference` 导入引用类型，以 `Reference(key, name, short, version, revision, summary)` 描述可选择的对象。key 是内部键，name 是业务名称，short 是唯一且稳定的短名，version 是对象版本，revision 是上次改动的实例修订号。可用对象的 describe() 公开名称、短引用与摘要。

在业务事务内调用 ctx.resolve(value, candidates, field="字段路径")。候选集应覆盖所有合法匹配项。返回匹配的 Reference，用 key 和 version 落实选择。名称与短名按观察时的修订核实，带版本的短引用精确匹配，当前事务新增对象用 ctx.revision + 1。歧义返回 candidates，过期返回 current。保存实际选用的版本，独立对象可分别推进。模型负责明确依据，架构决定随附材料的含义。

## 开发维护

可选的 maintenance(ctx) 返回需要精确编辑的操作及其字段契约，交给 act(ctx) 复用业务校验与事务。维护操作独立于日常能力和流程转换，名称须避开保留操作。运行菜单只由 observe 和声明决定。

用 RUN maintain ID 查询维护契约。RUN maintain ID 操作名 --values - 从标准输入接收参数，可带 --check、--expected-revision 和 --request-id。Python 入口为 Runtime.maintain 或 Instance.maintain。正式编辑保留审计事件，封存后只读。

## 配合声明式流程

使用 [flow](compilation.md) 时，ctx.phase 为本次操作开始时的状态。表单和目标状态由声明给出。observe 省略 actions 即开放当前状态的全部声明操作。若要收窄，返回允许的操作名到空对象的映射，例如 {"actions":{"送审":{}}}。can_finish=false 可以进一步关闭封存。完全由 Python 动态定义操作和表单时省略 flow。

定义 act 后，每个 flow 业务操作都会调用它，参数已按声明校验。成功返回后由运行时转换状态。举例，若 inputs 中有明细 lines，付款操作 pay 声明了整数 amount，可以用以下扩展核对总额。

~~~python
from actrell import InvalidRequest

def act(ctx):
    if ctx.action == "pay":
        amount = ctx.values["amount"]
        if amount != sum(ctx.inputs["lines"]):
            raise InvalidRequest("付款额应等于明细合计", field="amount")
        ctx.state["paid"] = amount
        return {"paid": amount}
~~~

## 私有 SQLite

可选用 `from actrell.extensions.sqlite import Database, page`。`store = Database("work.sqlite")` 只声明文件名，每次从 ctx.data_dir 定位当前实例。内核可以使用 File 或 SQLite。

- initialize 中用 `with store.initialize(ctx) as db:` 建业务表，actrell_commits 表由助手维护。只读函数用 `with store.read(ctx) as db:`。
- act 返回 `store.apply(ctx, update)`。同步回调 `update(db, ctx, revision)` 在事务内操作业务表、更新 ctx.state 并返回 JSON 对象。revision 为本次提交后的实例修订号。事务提交、回滚和连接关闭交给助手，回调中使用 execute 或 executemany，避免自行提交或使用会隐式提交的 executescript。
- 助手同事务保存请求号、修订、操作、参数、结果和状态。中断恢复时核对原请求并还原结果与 ctx.state。外部系统的写入需要各自的幂等措施。
- `page(db, ctx, sql, params)` 接收有稳定排序的 SELECT 和位置参数，自动追加 LIMIT、OFFSET。增量条件在 SQL 中声明并传 ctx.since。结果含 items，有后续时含 next_offset。

## 架构自有数据

ctx.data_dir 是该实例跨会话稳定的数据目录，架构可用任意 Python 依赖自行管理文件和数据库。模式 ctx.mode 为 live、trial 或 preview。试跑使用独立目录，预演使用临时副本。临时模块路径只存放源码。代码导入、查阅和预演应避免外部副作用。

内核负责本地实例修订与回执。自管数据库的架构负责业务事务，在同一次业务提交里按 ctx.request_id 保存可重放的操作结果。重试优先查原结果，再判断业务前置条件。操作中断时，act retry 使用相同编号和参数重新调用。若还需修改轻量状态，重放时也应从原结果恢复对应变更。永久拒绝用 InvalidRequest 表示尚未提交，结果未知的异常交由恢复处理。

封存后通过 Actrell 读取最终交付，架构自己的数据留在实例目录。按原版本备份整个项目实例和架构数据目录，试跑清理同时删除它的私有数据。

## 试跑核对

试跑时验证操作可达、状态变化和交付条件符合原文。另让只见过运行 Skill 的宿主处理一份业务委托，委托只给目标与材料。判断业务规则是否完整与检查交互协议可用性各自独立。发现协议问题时，在通用交互层复现和修复。
