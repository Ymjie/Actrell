# 在项目内复用完整架构

把[内核手册](authoring.md)的计数器保存为 `actrell_architectures/counter.py`。同目录新建 `pair.py`。主计数开始后才可增加副计数，主计数达到上限后副计数只读。父动作先试着更新副计数，再更新主计数。

```python
from actrell import action
from actrell.composition import Composition, Part
from . import counter

name = "paired-counts"
version = "1.0"
description = "两份独立计数，主计数满时冻结副计数。"
instructions = "任选同时增加或单独增加的表单。主计数到上限时完成。"


def primary_open(state):
    return counter.has_room(state["primary"])


def started(state):
    return state["primary"]["value"] > 0


def both_open(state):
    return started(state) and primary_open(state) and counter.has_room(state["secondary"])


composition = Composition(
    primary=Part(counter, "1.0"),
    secondary=Part(counter, "1.0", writable=primary_open,
                   guards={"increment": started},
                   exports={"increment": "add_extra", "read": "extra"},
                   instructions="用 add_extra 增加副计数，extra 查询。"),
)


def initial_state(limit: int = 3, start: int = 0):
    return {"primary": {"value": start, "limit": limit}, "secondary": {}}


@action(available=both_open)
def both(state, amount: int = 1):
    """主副计数各增加同样的数量。"""
    composition.call(state, "add_extra", amount=amount)
    return composition.call(state, "primary.increment", amount=amount)


def advance(state, flow):
    forms = flow.forms("both", "primary.increment", "add_extra")
    if forms:
        flow.offer("pair", "增加计数", forms)


def completion(state):
    if not primary_open(state):
        return {"primary": state["primary"]["value"], "secondary": state["secondary"]["value"]}
```

## 绑定与导出

- 模块级 `composition = Composition(分区名=Part(module, version, ...))`。每个分区名是 Python 标识符，版本必须精确匹配。父 `initial_state` 返回对象，同名键填部件启动参数，省略等于 `{}`，其余字段归父级。每次挂载独立初始化。项目给独立架构设置的启动默认值只作用于直接启动，部件用自身签名和父级传参。
- 默认导出 `primary.increment` 和 `primary.read` 这样的限定名。`exports` 是本地名到公开名的完整白名单。仅保留 `{"read": "extra"}` 即可裁掉写入。替换业务动作时排除旧导出，再声明父级动作。裁剪后原部件说明自动省略，按新名称补充 `instructions`。
- `writable` 限制该部件全部写动作。`guards` 按导出前的本地名限制特定动作，也适用于查询。条件只读父级总状态并返回布尔值，和部件原有条件同时成立才可执行。示例中初始值为零时先执行 `primary.increment`，随后可用 `both`。
- `Composition.call(state, 公开名, **参数)` 在父动作里按当前草稿重新检查可用性和参数，直接返回业务结果。宿主只能选择父级工作公开的表单。调用和父级写入共用事务，最后依次校验部件和父级。让异常传播到内核，捕获后正常返回可能提交前面的修改。

## 发现与再次组合

默认 `context` 给出 `parts` 中每个部件的摘要。父级可定义自己的 `context(state)` 与 `validate(state)`。顶层负责组织工作、选择表单、推进和验收，部件提供内部处理函数及状态规则。宿主领取时只看到父级选中的表单与绑定之外的字段。

在第三个项目模块中用 `from . import pair`，声明 `composition = Composition(line=Part(pair, "1.0"))`。启动参数例如 `{"line": {"limit": 5}}`。父级可以用 `flow.forms("line.both", "line.primary.increment")` 生成表单。重命名按直接子模块的公开名选择。注册拒绝循环引用、版本不符、重复导出和未知处理函数。
