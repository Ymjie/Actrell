# collection 1.0

按标识收集输入，检查名单、数量和附加条件，满足条件后封存。

模块 `actrell.atoms.collection`

members 为名单或 None，minimum 为门槛，replace 控制覆盖，entries 按标识保存输入，sealed 标记封存。

每个标识只计一次。封存时重新检查门槛和传入的条件，之后禁止写入。内容可见范围由架构控制。

## Python 接口

- `new(members: collections.abc.Iterable[str] | None = None, *, minimum: int | None = None, replace: bool = False) -> dict` 指定名单默认要求全部到齐。省略名单时开放加入，默认至少一项。

- `put(state: dict, key: str, value: Any) -> int` 登记一个 JSON 值，返回已收集的不同标识数。

- `entries(state: dict) -> dict` 返回当前全部输入的副本，包括未封存的内容。

- `missing(state: dict) -> list[str]` 按名单顺序返回未提交者。开放加入时返回空列表。

- `ready(state: dict, condition: collections.abc.Callable[[dict], bool] | None = None) -> bool` 数量达标后检查 condition(输入副本)。封存时传入相同条件。

- `progress(state: dict) -> dict` 返回 count、minimum、missing 和 sealed，省略输入内容。

- `seal(state: dict, condition: collections.abc.Callable[[dict], bool] | None = None) -> dict` 检查条件并封存一次，返回按标识组织的输入副本。

## 独立分区示例

```python
from actrell.atoms import collection

bids = collection.new(['A', 'B'], replace=True)
collection.put(bids, 'A', 20)
collection.put(bids, 'A', 15)
collection.put(bids, 'B', 18)
prices = collection.seal(bids)
```

```python
from actrell.atoms import collection

data = collection.new(minimum=2)
collection.put(data, 'sensor1', 5)
collection.put(data, 'sensor2', 8)
collection.seal(data, lambda entries: sum(entries.values()) > 10)
```

## 使用边界

每轮分别调用 `new`，把结果存在不同键下。成员和键须为非空白字符串，名单须非空、无重名。门槛为正整数，有名单时最多等于人数。`replace` 必须是布尔值。名单外、禁止覆盖时重复、封存后提交、条件返回非布尔值、未就绪或重复封存都会抛出 `ValueError`。`ready` 只判断收齐条件，写入前还要看 `sealed`。需要保密时对外只返回 `progress`。
