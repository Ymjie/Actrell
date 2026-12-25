# 定义架构

每个架构是一个 Python 模块或包。模块提供 `name`、`version`、`description`、初始化函数和至少一个动作。一个模块可以启动多个独立实例。

## 单文件示例

将以下代码保存为 `counter.py`，放在能够导入 `trellis` 的目录中。

```python
from trellis import action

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
import counter
from trellis import Runtime

runtime = Runtime(".")
runtime.register(counter)
instance = runtime.activate("counter", {"value": 10})
assert instance.execute("increment", {"amount": 5})["result"] == 15
assert runtime.open(instance.id).execute("read")["result"] == 15
```

## 接口契约

`initial_state` 的签名定义启动参数。动作的首个参数接收本次调用的 JSON 状态草稿，后续参数按名称传入。签名支持字符串、整数、浮点数、布尔值、列表、字符串键对象、`Literal` 和联合类型，未标注或 `Any` 接收任意合法 JSON 值。默认值参与校验和请求重放。函数说明写在 docstring，`@action(group="投票", examples=[{"voter": "Alice", "choice": "A"}])` 可指定分组和示例。

写动作直接修改草稿并返回可序列化的业务结果。用 `ValueError` 表达业务拒绝。事务覆盖实例文档内的数据，架构把业务变化表达为状态变更，外部操作由调用方完成。

- `@action(read_only=True)` 声明查询。`available=predicate` 接收状态并返回布尔值，控制动作发现与执行。例如 [投票](../../architectures/vote/__init__.py) 在达到法定人数后开放 `close`。
- 可选函数 `context(state)` 生成摘要，默认返回完整状态。`instructions` 提供使用说明。`validate(state)` 可以抛出异常或返回 False 拒绝状态。上述查询和检查若修改状态，运行时会报告错误。
- 单文件入口自动发现本模块声明的动作。多模块包在 `__init__.py` 显式导出 `actions = collect(api, review)`，其中 `collect` 从 `trellis` 导入。也可以将装饰过的函数直接列入 `actions`。

## 业务引用

[独立工作](../../architectures/solo/__init__.py) 以 `outcome` 启动，`criteria` 默认取目标本身，`constraints` 记录限制，`expected` 指定预期成果名称。

`publish` 接收引用文本 `ref` 并分配 `name@版本号`，`sources` 指向本实例已登记的版本。新版本会使依赖旧版的成果和依据过期。`evidence` 为每个条件记录依据，以最新记录为准。`finish` 检查预期成果、来源和依据，单条件可同时提交 `basis`。文件由调用者制作、核验与交付。
