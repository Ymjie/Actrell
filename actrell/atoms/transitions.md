# transitions 1.0

为每个对象独立维护状态，按同一张转换表发现、检查并执行操作。

模块 `actrell.atoms.transitions`

对象含 status 字段，可合并其他业务字段。rules 是 Python 字典 {当前状态: {事件: 目标状态或 (目标状态, 条件函数)}}。

条件函数只接收传给 can 或 apply 的局部对象副本，返回布尔值。跨分区条件可用闭包读取外层状态。条件函数应只读，避免递归查询同一事件。执行时重新检查，只更新 status。转换表与函数保存在架构定义中。

## Python 接口

- `new(initial: str) -> dict` 返回含初始 status 的独立对象。

- `can(state: dict, rules: dict, event: str) -> bool` 判断当前对象可否执行指定事件。

- `allowed(state: dict, rules: dict) -> list[str]` 按转换表顺序列出当前允许的事件名。

- `apply(state: dict, rules: dict, event: str) -> str` 校验并更新 status，返回目标状态。禁止的转换抛出 ValueError。

## 独立分区示例

```python
from actrell.atoms import transitions

rules = {'idle': {'start': 'busy'}, 'busy': {'stop': ('idle', lambda obj: obj['safe'])}}
unit = {**transitions.new('idle'), 'safe': False}
transitions.apply(unit, rules, 'start')
assert not transitions.can(unit, rules, 'stop')
```

```python
from actrell.atoms import transitions

flow = {'draft': {'send': 'sent', 'drop': 'void'}}
item = transitions.new('draft')
assert transitions.allowed(item, flow) == ['send', 'drop']
```

## 使用边界

为每个对象单独调用 `new`，多个对象可以共用一张规则表。用 `can` 控制可用性，执行时把同一规则交给 `apply`。表中缺少状态或事件时视为禁止。空白初态、空白目标、条件返回非布尔值和执行被禁止的事件会触发 `ValueError`。当前状态无出边时 `allowed` 返回空列表。
