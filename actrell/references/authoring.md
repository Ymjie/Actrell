# 编写架构

在用户目录 ~/.actrell/architectures/名称/ 下写 ARCHITECTURE.md，明确使命、自由度和验收标准。ACTRELL_HOME 可以替换用户目录。可附 [DEFINITION.json](compilation.md)、architecture.py 或含 __init__.py 的 architecture/、references/ 下的 Markdown 和 requirements.txt。单文件与包入口二选一。额外依赖由架构作者列明，在运行时解释器环境中安装。

RUN architectures NAME 显示路径、代码清单、依赖、内容版本和授权状态。Python 在宿主进程运行，用户审核后以 RUN trust 库名/名称 --version VERSION 授权，撤销时附 --revoke。发现只读文件。原文、代码、资料或依赖变化会形成新版本。历史实例继续使用当时的快照及对应版本授权。

## 面向执行者的契约

执行者通过 start {} 获取 inputs 和 fill。用规则说明当前目标、操作的含义、引用格式和完成依据。为有歧义的字段写 description，为有限选项写 enum。每次观察只提供当前可用操作。长说明用 guides 或局部引用，操作结果返回继续办理所需的引用和版本。将运行所需的原则写入 rules 或当前的智能行为。

## 可选 Python 接口

只导出需要的同步单参数函数。每次调用从快照加载模块，包内使用相对导入。声明操作的字段见[数据契约](contracts.md)。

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

- initialize 在新实例中执行。act 接收 ctx.action 和校验过的 ctx.values。两者可以修改 ctx.state，操作返回简短 JSON 对象。业务拒绝在提交前抛出 actrell.InvalidRequest(message, field=字段名)。
- observe 返回模型可见的 JSON 对象，actions 将当前可用操作名映射到字段规格。使用 ctx.ref、since、offset、limit 实现局部查询，默认视图用于核对可执行操作。设置 can_finish=false 可关闭交付入口，同时在 evaluate 返回待解决的缺口。恢复交付条件后再开放，并用 evaluate 校验本次实际提交的依据。保留操作名 record、finish、retry。架构说明可以指向自己的 references/ 下的资料。宿主按 ref 读取固定版本。
- evaluate 返回当前缺口字符串数组。确认时 ctx.action 为 finish，ctx.values 是最终提交。一般观察时 ctx.action 为 None。observe 和 evaluate 读取状态副本，保持无副作用。
- ctx.instance_id、inputs、definition、records、revision 提供实例事实。records 是独立的开放记录，严控数据的架构可设 records=false。

字段契约校验类型和取值范围。可确定计算的业务条件由 evaluate 复算。返回缺口会拒绝本次封存，宿主可按反馈修订。

## 智能行为

定义或 observe(ctx) 可用 intelligence 将操作名映射到需要宿主判断的问题。静态指引在操作可用时显示，动态指引只能绑定当次可用操作，同名字段覆盖静态值。purpose 为必填的业务问题，context 是 JSON 材料或引用，guidance 为判断原则数组，independent=true 表示需要独立复核。例如声明以下片段来引导最终交付。

~~~json
{"intelligence":{"finish":{"purpose":"比较两份方案，给出建议","guidance":["说明可能改变选择的条件"]}}}
~~~

宿主在收到 focus 后自行推理、调查或委派，再通过对应操作提交。给每个独立问题一个操作名。把相关材料的当前版本随 context 返回，避免加入无关的全局修订、时钟或随分页变化的信息。较长材料提供可读引用。运行时把问题、上下文和表单绑定为固定值 _basis，提交时核对并移除该值。需要限制整份实例时另用 expected_revision。独立性和必要条件由架构结合实际经办记录校验。可选探索方向可同时提供多个操作。

observe 用 actions 声明操作，其他自定义键作为观察内容返回。on_demand 数组可列出当次希望按需读取的操作名。按需操作和超出 focus 摘要容量的问题通过 more 的 action/ 引用取得完整底稿与判断要求。智能行为省略 context 时默认绑定整个实例修订，独立问题可显式提供材料及版本来缩小绑定范围。

用试跑回执的 actions 或 more 验证操作确实能提交、结果符合原文。再让只见过运行 Skill 的宿主处理一份业务委托。委托只给目标与材料。若宿主需要了解架构内部规则才能继续，把缺失的业务信息补在该架构的 rules、focus、操作表单或回执里。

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

## 架构自有数据

ctx.data_dir 是该实例跨会话稳定的数据目录，架构可用任意 Python 依赖自行管理文件和数据库。模式 ctx.mode 为 live、trial 或 preview。试跑使用独立目录，预演使用临时副本。临时模块路径只存放源码。代码导入、查阅和预演应避免外部副作用。

内核负责本地实例修订与回执。自管数据库的架构负责业务事务，在同一次业务提交里按 ctx.request_id 保存可重放的操作结果。重试优先查原结果，再判断业务前置条件。操作中断时，act retry 使用相同编号和参数重新调用。若还需修改轻量状态，重放时也应从原结果恢复对应变更。永久拒绝用 InvalidRequest 表示尚未提交，结果未知的异常交由恢复处理。参见[通用黑板双图](../architectures/blackboard/ARCHITECTURE.md)。

封存后通过 Actrell 读取最终交付，架构自己的数据留在实例目录。按原版本备份整个项目实例和架构数据目录，试跑清理同时删除它的私有数据。
