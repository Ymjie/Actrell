# 为当前项目开发架构

先确认当前需求里有哪些状态或约束需要 Trellis 维护。用 Skill 同目录的 `run`，下文用 `RUN` 代表它的绝对路径。优先从命令获取契约。需要了解项目特有实现时再查看相应定义。

## 选择实现

- 用 `RUN architectures 名称 --dev` 查看已有定义的 Python 模块、版本、原始启动参数、动作和部件。`RUN atoms` 列出公共原子，`RUN atoms 名称` 查用法。按需查询，已有架构也可直接作为部件。
- 已有架构满足目标时直接使用。要继承现有动作时用 `Part` 引用整个架构。需要自定动作时选用匹配的原子，把特有规则写在项目模块内。可以混合这两种方式，也可以只写 Python。
- 新建 `trellis_architectures/模块名.py`，模块名用 Python 标识符。选择未占用的文件和架构名。引用已安装定义用返回的 `module` 路径，在同一项目包内引用其他项目定义用 `from . import 模块名`。已有定义的实例绑定名称与版本，派生时使用新名称。修改状态含义或契约时更新版本及引用。

## 从需求选用原子

列出各对象需要保存的内容、哪些变化会使已有结果失效、每个动作在什么条件下才可执行。用 `RUN atoms` 核对当前安装的能力。按需读取 `RUN atoms 名称` 返回的 `module`、`state`、`methods`、`guarantees` 和 `examples`。

- 按来源去重、收齐和封存，考虑 `collection`。按对象修订并校验来源，考虑 `revisions`。按对象当前状态限制变化，考虑 `transitions`。同一能力可在多个分区、对象或轮次独立初始化。
- 原子是普通 Python 模块。用 `new` 生成局部 JSON 数据，动作显式传入对应分区。转换表和函数放在模块中。可用 `used_atoms` 声明跨文件使用的原子，用 `authoring` 说明可扩展位置。
- 有来源关系的对象用同一个 `revisions.new()` 分区，以不同的键区分对象。`sources` 填同一分区返回的修订 ID。每次换版时明确哪些局部状态需要重新初始化。
- `transitions.can(obj, rules, event)` 和 `apply` 的条件函数只收到 `obj` 的副本。跨分区条件可用接收总状态的函数统一检查，或用闭包捕获其他分区。条件函数内避免递归查询同一事件。
- 架构负责提供业务动作、可见范围、参数校验和指引。所有分区共享当前动作的事务。用相同判断实现发现和执行，依赖参数的限制在动作内检查。

例如设备从两个不同来源获取读数后才能停机。读数按来源替换，停机条件依赖读数收集进度，两个分区在一次动作中共同更新。

```python
from trellis import action
from trellis.atoms import collection, transitions

name = "sampling"
version = "1.0"
description = "收齐不同来源的读数后停机。"
instructions = "用 sample 登记读数，收齐后用 stop 停机并返回读数。"
used_atoms = (collection, transitions)


def enough(state):
    return collection.ready(state["readings"])


FLOW = {"running": {"stop": ("stopped", enough)}}


def initial_state(minimum: int = 2):
    return {**transitions.new("running"), "readings": collection.new(minimum=minimum, replace=True)}


def context(state):
    return {"status": state["status"], **collection.progress(state["readings"])}


@action(available=lambda state: state["status"] == "running")
def sample(state, source: str, value: int):
    """登记或更新一个来源的读数。"""
    return collection.put(state["readings"], source, value)


@action(available=lambda state: transitions.can(state, FLOW, "stop"))
def stop(state):
    """停机并封存本次读数。"""
    transitions.apply(state, FLOW, "stop")
    return collection.seal(state["readings"])
```

## 组合或二次开发

用 `Composition` 声明部件。每个 `Part` 引用原定义和确切版本。`initial_state` 中同名分区填写该部件的**启动参数**，运行时会初始化为独立的局部状态，其他字段由本架构维护，可以直接放入原子生成的局部数据。示例两次引用下文的 `counter.py`，两个分区独立计数。

```python
from trellis.composition import Composition, Part
from . import counter

name = "paired-counts"
version = "1.0"
description = "主计数达到上限后冻结副计数。"
instructions = "用 count.increment 增加主计数，达到上限后副计数只可查询。"


def below_limit(state):
    return state["count"]["value"] < state["limit"]


composition = Composition(
    count=Part(counter, "1.0"),
    secondary=Part(counter, "1.0", writable=below_limit),
)


def initial_state(limit: int, start: int = 0):
    return {"limit": limit, "count": {"value": start}, "secondary": {}}
```

- 默认动作名为 `分区名.动作名`。`Part(..., guards={"increment": below_limit})` 给指定动作叠加可用条件，`writable` 限制全部写动作。条件接收组合总状态，返回布尔值。需要按动作参数拒绝时，在自定义动作内校验。
- `Part(..., exports={"read": "total"})` 仅导出指定动作并改名。替换动作时排除原导出，在新模块用 `@action` 实现新动作。用 `composition.call(state, "count.increment", amount=1)` 在同一事务中调用已导出的动作。跨部件操作失败时抛出异常，整个动作回滚。
- 默认摘要列出各分区摘要和当前可用动作。可用 `context(state)` 定制，注意提供新增字段和当前限制。规则改变或改名时，用 `Part(..., instructions="...")` 更新部件说明，整体规则写入模块的 `instructions`。组合结果可再次作为 `Part` 使用。

## 从零编写或补充动作

只需 Python 标准库和 `trellis` 公共接口。下面是完整的独立模块 `counter.py`。

```python
from trellis import action

name = "counter"
version = "1.0"
description = "维护一个计数器。"
instructions = "用 increment 增加，read 查看当前数值。"


def initial_state(value: int = 0):
    return {"value": value}


@action(examples=[{"amount": 2}])
def increment(state, amount: int = 1):
    """增加计数。"""
    state["value"] += amount
    return state["value"]


@action(read_only=True)
def read(state):
    """读取计数。"""
    return state["value"]
```

签名使用具名参数、JSON 基本类型、`list[T]`、`dict[str, T]`、联合类型或 `Literal`。状态和结果都要能序列化为 JSON。写动作只修改传入的状态草稿，用 `ValueError` 拒绝非法参数。外部工作由调用者执行。模块导入时只声明定义。

`@action(available=条件函数, examples=示例函数)` 的两个函数各接收 state，分别返回布尔值和参数对象列表。发现与执行共用条件。可选的 `validate(state)` 用异常或 False 拒绝非法状态。`context(state)` 默认返回整个状态，按需提供精简、可公开的摘要。查询、校验和示例都应只读。

## 验证、注册与使用

1. 先在临时项目中写入候选模块和所需项目依赖，保留相对包结构。用 `RUN --project 临时目录 --register trellis_architectures.模块名 architectures 架构名` 验证。后续测试命令使用相同前缀。
2. 用小数据 `activate`，检查 `context`、`describe` 和动态示例。通过 `execute` 验证至少一条正常路径、关键限制触发时的拒绝和重新打开后的状态。修正后重测。测试实例留在临时目录。
3. 将通过验证的模块放入目标项目。用 `RUN --register trellis_architectures.模块名 architectures 架构名` 核对目标项目中的名称和默认值。合并原始 `.trellis/config.json`，只在 `architectures.modules` 中追加缺少的模块路径，保留其他设置。首次创建的配置可以是 `{"architectures":{"modules":["trellis_architectures.counter"]}}`。用同目录临时文件原子替换，发现并发修改时重新读取合并。
4. 用 `RUN architectures 架构名` 验证自动注册。失败时撤回本次配置增量并修正。成功后用正式参数创建实例，继续用户的任务。交付时说明生成的模块、验证情况和实例 ID。
