# 项目架构的内核契约

先列出要持久化的对象、合法初态、每个动作的输入、允许条件、写入和返回值。把必须一起成功的更新放在同一动作。由调用者执行文件操作和外部工作，事务只能回滚实例内的修改。

## 放在哪里

在临时项目验证后，业务模块放入目标项目 `<project-root>/actrell_architectures/<module>.py`。复杂定义可用 `actrell_architectures/<module>/__init__.py` 和同包子模块。模块名用 Python 标识符，项目内引用使用相对导入。登记到目标项目 `.actrell/config.json`，在该项目创建正式实例。Skill 安装目录只提供运行时与资料，仓库的 `actrell/architectures/` 专供内置架构维护。普通项目开发只修改项目文件。

## 单对象与条件动作

保存为 `actrell_architectures/counter.py`。一个数值和读写动作即可表达基本计数。加入上限时，让发现和执行共用 `has_room`，再由写动作校验本次增量。

```python
from actrell import action

name = "counter"
version = "1.0"
description = "在上限内累计计数。"
instructions = "用 increment 增加计数，到达上限后用 read 查看。"


def initial_state(value: int = 0, limit: int = 10):
    return {"value": value, "limit": limit}


def validate(state):
    if not 0 <= state["value"] <= state["limit"]:
        raise ValueError("counter out of range")


def has_room(state):
    return state["value"] < state["limit"]


def context(state):
    return {"value": state["value"], "remaining": state["limit"] - state["value"]}


def sample(state):
    return [{"amount": min(2, context(state)["remaining"])}]


@action(group="计数", available=has_room, examples=sample)
def increment(state, amount: int = 1):
    """增加正整数，最多加到上限。"""
    if amount <= 0:
        raise ValueError("expected a positive amount")
    state["value"] += amount
    return state["value"]


@action(read_only=True, group="计数")
def read(state):
    """返回当前值。"""
    return state["value"]
```

- `name`、`version`、`description` 是非空字符串。`instructions` 是可选的长期指引。实例绑定名称和版本，重开时须匹配。改变状态含义或契约时升级版本，需并存时另取名称。
- `initial_state` 和动作均用同步函数。启动参数和动作参数以 JSON 对象按名传入，首个状态参数由内核传给动作。禁止多余参数。支持 `str/int/float/bool`、`list[T]`、`dict[str, T]`、`Literal`、联合类型和 `None`。无标注或 `Any` 接受任意 JSON 值。默认值也参与校验。状态、结果、示例均限 JSON，键用字符串，数字有限。
- 至少声明一个动作。`@action` 可直接使用，函数名和 docstring 生成动作名和说明。单文件自动收集本模块动作，多文件入口可用 `from actrell import collect`、`from . import api, audit` 和 `actions = collect(api, audit)` 显式导出。重名会拒绝注册。
- `available(state)` 返回严格布尔值，仅判断当前状态。动作内用 `ValueError` 拒绝具体输入。`examples` 接受参数字典列表或返回列表的函数。`context` 默认返回全状态，按需裁剪公开摘要。查询、条件、示例、摘要和校验只读。
- 写动作修改本次草稿。初始化、读取和变更提交前会执行可选的 `validate(state)`。抛出异常或返回 `False` 拒绝状态。上例超限会在改值后被校验拒绝，整次写入回滚。业务结果由动作单独返回。

## 多个独立分区一起更新

另建模块，导入 `action` 并声明新的名称、版本、描述。以下函数给两个分区分别创建对象。总量守恒，第二步失败时第一步也回滚。

```python
def initial_state(units: int = 10):
    if units < 0:
        raise ValueError("negative units")
    return {"free": {"value": units}, "used": {"value": 0}}


@action
def reserve(state, amount: int):
    if amount <= 0:
        raise ValueError("invalid amount")
    state["used"]["value"] += amount
    if amount > state["free"]["value"]:
        raise ValueError("insufficient units")
    state["free"]["value"] -= amount
    return state["used"]["value"]
```

## 注册和执行

以下脚本在临时项目根目录运行。将安装的 `actrell/` 的父目录加入 `PYTHONPATH`。`Runtime.register` 接受已导入模块，只对本 Runtime 生效。已由配置注册的定义可直接使用。

```python
from actrell import ExecutionOptions, Runtime
from actrell_architectures import counter

runtime = Runtime(".")
runtime.register(counter)
assert "limit" in runtime.describe("counter")["inputs"]
item = runtime.activate("counter", {"limit": 4})
revision = item.context()["revision"]
params = item.describe("increment")["examples"][0]
preview = item.execute("increment", params, options=ExecutionOptions(check=True))
assert preview["changed"] and item.state["value"] == 0
opts = ExecutionOptions(request_id="step-1", expected_revision=revision)
assert item.execute("increment", params, options=opts)["result"] == 2
assert item.execute("increment", params, options=opts)["reused"]
assert runtime.open(item.id).execute("read")["result"] == 2
```

`Instance.context()` 含 `instance_id`、`revision`、`instructions`、`groups`、`context`。`describe()` 的 `actions` 只列可用动作，`describe(name)` 给出参数与示例。`state` 是独立快照。`execute(name, params=None, *, options=...)` 返回 `instance_id`、`revision` 和 `result`。初始修订号为 1，只有状态变化才加一。

写动作可用 `check=True` 预演，返回 `changed`，不保存状态或回执。从首次正式写入起给每个逻辑请求一个非空 `request_id`。同实例同键、同动作和补齐默认值后的相同参数优先重放原回执，换动作或参数触发 `RequestConflict`。新请求的 `expected_revision` 与当前值不符时触发 `RevisionConflict`，重新读取并决定下一步。
