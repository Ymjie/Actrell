# 定义架构

每个架构是一个 Python 模块或包。模块提供 `name`、`version`、`description`、初始化函数和至少一个动作。一个模块可以启动多个独立实例。

## 单文件示例

将以下代码保存为目标项目的 `actrell_architectures/counter.py`，在项目根目录运行示例，确保可导入 `actrell`。

```python
from actrell import action

name = "counter"
version = "1.0"
description = "维护一个计数器。"


def initial_state(value: int = 0):
    return {"value": value}


@action
def increment(state, amount: int = 1):
    """增加计数。"""
    state["value"] += amount
    return state["value"]


@action(read_only=True)
def read(state):
    """读取计数。"""
    return state["value"]
```

```python
from actrell_architectures import counter
from actrell import Runtime

runtime = Runtime(".")
runtime.register(counter)
instance = runtime.activate("counter", {"value": 10})
assert instance.execute("increment", {"amount": 5})["result"] == 15
assert runtime.open(instance.id).execute("read")["result"] == 15
```

## 接口契约

`initial_state` 的签名定义启动参数。动作的首个参数接收本次调用的 JSON 状态草稿，后续参数按名称传入。签名支持字符串、整数、浮点数、布尔值、列表、字符串键对象、`Literal` 和联合类型，未标注或 `Any` 接收任意合法 JSON 值。默认值参与校验和请求重放。函数说明写在 docstring，`@action(group="操作", examples=[{"amount": 2}])` 可指定分组和示例。

写动作直接修改草稿并返回可序列化的业务结果。用 `ValueError` 表达业务拒绝。事务覆盖实例文档内的数据，架构把业务变化表达为状态变更，外部操作由调用方完成。

- `@action(read_only=True)` 声明查询。`available=predicate` 接收状态并返回布尔值，控制动作发现与执行。
- 可选函数 `context(state)` 生成摘要，默认返回完整状态。`instructions` 提供使用说明。`validate(state)` 可以抛出异常或返回 False 拒绝状态。上述查询和检查若修改状态，运行时会报告错误。
- 单文件入口自动发现本模块声明的动作。多模块包在 `__init__.py` 显式导出 `actions = collect(api, review)`，其中 `collect` 从 `actrell` 导入。也可以将装饰过的函数直接列入 `actions`。

## 选择复用边界

要沿用业务动作时引用完整架构。要控制动作和数据语义时，在架构函数中调用 Python 原子。两者可在同一实例中使用。新的公共原子要有清晰的局部状态、可独立验证的规则和多种不同场景的复用证据。

当前安装的原子及其状态契约、公开方法、保证条件和示例由 `run atoms` 与 `run atoms 名称` 动态返回。`architectures 名称 --dev` 展示原始初始化签名、动作、组成关系和扩展说明。入口直接导入的原子模块可以自动识别，多文件架构可用 `used_atoms = (模块, ...)` 声明实际依赖，用 `authoring` 补充局部状态与查询入口。`Composition` 递归展示部件、裁剪和附加限制。

编写公共原子时，在模块里声明 `state_contract`、`guarantees` 和 `examples`。方法签名和说明由发现接口从公开函数读取。

## 复用已有架构

完整架构和项目模块都可作为部件。编写指南演示了如何引用两次同一个项目定义，并根据主计数限制副计数的写入。[组合示例](../../actrell/references/composition.md)

`composition` 的每个关键字指定独立状态分区。`initial_state` 在分区中填写该部件的启动参数，省略时传空对象。其余字段归组合架构。部件按引用版本加载，复用原动作签名、条件、动态示例及校验。组合结果可以再次传给 `Part`。项目内用相对导入引用其他定义。

- 默认导出 `部分名.动作名`。`exports={"increment": "add"}` 只导出指定动作并改名。按需定义新的 `@action`，替换动作时先从原导出中排除。重名、版本冲突和循环组合在注册时拒绝。
- `guards` 以部件原动作名为键，`writable` 额外限制该部件所有写入。两者接收组合总状态，和原条件共同决定可用性。父级动作内用 `composition.call(state, "count.increment", amount=1)` 调用已导出动作，所有变化在父动作结束时一并校验和提交。异常向外传播会回滚本次操作。
- 默认摘要含各分区摘要和当前可用动作。按需定义整体 `context` 与 `validate`。裁剪导出后原说明自动省略，使用 `Part(..., instructions="...")` 说明新用法。规则变化时同步调整摘要、指引和版本。

需要混合完整架构、原子和自定义 Python 时，先按[随包索引](../../actrell/references/capabilities.md)读取相关模块页，再在父架构中声明部件和局部状态。具体能力及接口以发现结果为准。见[组合回归用例](../../tests/cases/test_composition.py)。

## 给 Agent 提供协作指引

`instructions` 说明架构长期适用的规则，包括谁可以操作实例、怎样传递材料和结果、如何验收。用 `context(state)` 返回当前决策所需的摘要。摘要结构由架构选择。请在说明中指出如何使用当前指引，例如下文自定义的 collaboration 字段。具体任务和材料通过只读动作单独获取。

例如，在上述计数器模块里加入以下说明，Agent 就能按目标数值判断下一步。

```python
instructions = "达到 10 后报告数值。需要复算时，可把当前数值交给另一位成员核对。"


def context(state):
    value = state["value"]
    step = "报告当前数值。" if value >= 10 else "用 increment 增加到 10，按需复算。"
    return {"value": value, "collaboration": {"instructions": [step]}}
```

业务限制写进动作和 `available` 条件。让指引、可用性判断与 `examples(state)` 共用同一份业务状态，操作对象或轮次改变时更新示例。在私有材料、独立复核等场景下，明确成员可获取的材料、文件范围、通信方式和公开时机。将这些要求写进可直接转发的单份任务。能打开完整实例的调用者也能读取完整状态，实际访问权限由执行环境控制。

## 多模块架构

将不同用途的动作写在独立模块里，在包入口导入模块并调用 `collect`。它只收集该模块定义的装饰函数，函数名就是动作名。重名动作会在注册时报错。共享函数可以直接列入导出元组。

当示例依赖实例数据时，可以传入 `examples=sample`，令 `sample(state)` 返回一组示例参数。读取动作说明时会生成这些示例。

自定义架构的名称和版本随实例提交。修改已有状态的含义或动作契约时，应更新版本号。用新的运行时注册对应版本的模块后再打开实例。详见 [Python 运行时](runtime.md)。
