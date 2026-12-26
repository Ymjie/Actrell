# 项目架构的内核契约

在临时项目中创建 `actrell_architectures/`。单文件用 `模块名.py`，多文件用 `模块名/__init__.py` 和相对导入。最终按[测试与登记](testing.md)写入目标项目。架构定义业务规则和工作能力，宿主使用[统一运行协议](../SKILL.md)。

## 固定工作

保存为 `actrell_architectures/counter.py`。每次推进开放一次计数，达到上限时封存。工作由一个稳定的业务键标识。重复推进时使用同一键保留已经发出的工作。

```python
from actrell import action

name = "counter"
version = "1.0"
description = "累加至目标值。"
instructions = "按实际增量填写正整数。"
input_fields = {"limit": {"minimum": 1, "description": "目标值"}}


def initial_state(value: int = 0, limit: int = 10):
    return {"value": value, "limit": limit}


def validate(state):
    if not 0 <= state["value"] <= state["limit"]:
        raise ValueError("counter out of range")


def has_room(state):
    return state["value"] < state["limit"]


def context(state):
    return {"value": state["value"], "remaining": state["limit"] - state["value"]}


@action(available=has_room)
def increment(state, amount: int = 1):
    """增加正整数，最多加到目标值。"""
    if amount <= 0:
        raise ValueError("expected a positive amount")
    state["value"] += amount
    return state["value"]


@action(read_only=True)
def read(state):
    """查询计数。"""
    return state["value"]


def advance(state, flow):
    flow.offer("count", "提交一次实际增量", flow.forms("increment"), details=context(state))


def completion(state):
    if not has_room(state):
        return {"value": state["value"]}
```

- `name`、`version`、`description` 为非空字符串，`instructions` 为长期指引。实例绑定架构名和版本。用同步函数与有限 JSON 值，键均为字符串。`initial_state` 使用具名参数，支持 `str/int/float/bool`、`list[T]`、`dict[str, T]`、`Literal`、联合类型、`None`、`Any`。`input_fields` 补充说明与约束。`validate(state)` 在创建、打开和提交时执行，抛错或返回 False 拒绝整个草稿。
- `@action` 标记可复用的内部处理函数。第一参数是业务状态，其余参数从签名生成契约。`available(state)` 返回严格布尔值，表单生成和正式提交都检查。`read_only=True` 用于内部查询。多文件入口用 `from actrell import collect` 和 `actions = collect(api, audit)` 收集模块内的处理函数，也可显式列出。业务校验用 `ValueError` 拒绝，让异常传出事务。外部操作由宿主在实例事务之外完成。
- `advance(state, flow)` 一次推进一个确定性步骤。每次重申所有仍然有效的固定工作 `flow.offer(key, objective, forms, details=..., materials=..., requirements=..., acceptance=..., review=False, submission=...)`。失去适用条件的固定工作会撤销，旧领取随之失效。需要换版时使用包含新业务版本的键。`completion(state)` 返回 None 表示未完成，返回交付对象表示可以封存，推进前后都检查。先结清必要工作，未领取的可选固定工作随封存撤销。封存后仅能查询或重放历史请求。
- `flow.forms("a", "b")` 选取当前可用的写入表单。也可用 `{"选择": flow.form("choose", bind={"round": 3}, choices={"option": ["甲", "乙"]})}` 固定轮次和候选项。`more=True` 记录一次中间结果，返回同一工作的新领取凭据。`auxiliary=True` 表示退出等独立决定，使用自身字段。`exclusive=True` 要求其他提议工作已结清。

## 动态工作

下面是独立的开放式项目模块。LLM 自由提议并增加提交字段。内核保存完整结果，架构只采纳所需内容。

```python
name = "observations"
version = "1.0"
description = "收集观察，主控选定最终记录。"


def initial_state(goal: str):
    return {"goal": goal, "records": [], "selected": None}


def context(state):
    return state


def proposals(state):
    if state["selected"]:
        return {}
    choices = {"observe": {"description": "记录一项观察",
                           "submission": {"note": {"type": "string", "minLength": 1}}}}
    if state["records"]:
        choices["select"] = {"description": "选定最终记录", "exclusive": True,
                             "submission": {"source": {"type": "reference", "enum": state["records"]}}}
    return choices


def receive(state, work, result):
    if work["kind"] == "observe":
        state["records"].append(result["result_id"])
    else:
        state["selected"] = result["values"]["source"]


def completion(state):
    if state["selected"]:
        return {"ref": state["selected"]}
```

- `proposals(state)` 返回种类到声明的映射。每种可声明 `description`、`inputs`、`submission`、`requirements`、`acceptance`、`review`。`exclusive` 适合最终交付，与其他动态提议互斥。使用内部处理函数时可填 `handler` 生成基础提交字段，`bound` 列出运行时绑定的字段名。在推进中通过 `flow.form` 绑定具体值。
- `prepare(state, work)` 可在登记时写入业务分区，返回值保存在 `work["binding"]`。`work` 含 `work_id`、`kind`、`objective`、`inputs`、`materials`、`requirements`、`acceptance`、`review`、`submission`。仅执行确定性检查。语义判断交给宿主。
- 省略 `advance` 时自动开放所有已登记提议。自定义调度时从 `flow.active` 查看活动工作，遍历 `flow.queued` 并调用 `flow.start(work, details=..., forms=...)` 安排本轮工作。省略 forms 使用结果表单。固定工作与动态工作可同时提供。
- `receive(state, work, result)` 在成功提交时采纳结果。`result` 含 `result_id`、`work_id`、`version`、`author`、`form`、`values` 和可选的处理函数返回值 `output`。要求复核时，最终结果通过独立复核后才会调用处理函数及 receive，退回可用 `rejected(state, work, review)` 处理。使用 `work_current(state, work)` 返回布尔值校验业务版本，`visible(state, work, result)` 控制结果查询和作为引用的可见性。
- `context(state)` 返回摘要，`references(state)` 返回业务引用名到详情的映射。避开运行时的 W 和 R 数字编号。只读回调使用业务状态，不读记忆。实际会话隔离及文件权限由宿主落实。

## 字段契约

字段以参数名映射到规格。`type` 可取 `string/integer/number/boolean/null/object/array/reference`，可选 `description`、`enum` 或独立的 `anyOf`。数组用 `items`、`minItems/maxItems`，对象用递归的 `fields` 或 `additionalProperties`，数值用 `minimum/maximum`，字符串用 `minLength/maxLength`。命名字段默认必填，可用 `required:false` 或 `default`。新增字段与基础同名时要求定义一致。使用有效工作、成果或业务引用。领取后需要变更的要求通过新提议关联已有工作。

## Python 调用

在临时项目根目录运行，将安装包的父目录加入 `PYTHONPATH`。

```python
from actrell import ExecutionOptions, Runtime
from actrell_architectures import counter

runtime = Runtime(".")
runtime.register(counter)
item = runtime.activate("counter", {"limit": 2})
assert not item.advance()["completed"]
work = item.claim()["works"][0]
args = {"amount": 2}
preview = item.submit(work["claim"], args, options=ExecutionOptions(check=True))
assert preview["changed"] and item.state["value"] == 0
opts = ExecutionOptions(request_id="step-1", expected_revision=preview["revision"])
assert item.submit(work["claim"], args, options=opts)["output"] == 2
assert runtime.open(item.id).submit(work["claim"], args, options=opts)["reused"]
assert item.advance()["completed"]
```

`Runtime.register` 仅对当前运行时有效。`Instance.propose(params)`、`claim(limit=None, work_id=None)`、`submit(claim, params=None, form=None, by=None, control=None, reason=None)`、`advance()` 与 `memory(memory_id=None, content=None, version=None)` 的写入均可用关键字 `options`。补充参数使用关键字。`context(ref=None, memory_id=None)` 按需加载资料。业务写入初始修订为 1，有变化才加一，记忆使用单独版本。同实例请求 ID 重试优先重放，参数变化触发 `RequestConflict`。并发冲突触发 `RevisionConflict`，重新读取后决定。
