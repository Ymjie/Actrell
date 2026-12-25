# revisions 1.0

按对象追加修订，保留历史，跟踪确切来源和传递失效。

模块 `actrell.atoms.revisions`

latest 将对象键映射到最新修订 ID，records 按 ID 保存记录。记录含 id、key、number、value、metadata、sources。

每个对象独立递增。有来源关系的对象放在同一分区，用不同的对象键区分。来源 ID 必须对应本分区中的有效修订。禁止更新导致自身来源失效。读取和写入都隔离可变数据。

## Python 接口

- `new() -> dict` 创建独立的修订分区。

- `get(state: dict, revision_id: str) -> dict` 按修订 ID 读取记录副本，可读取过期记录。未知 ID 抛出 ValueError。

- `current(state: dict, key: str) -> dict | None` 返回对象最近一条记录或 None。来源有效性另用 valid 检查。

- `history(state: dict, key: str | None = None) -> list[dict]` 按追加顺序返回全部记录或一个对象的修订。

- `lineage(state: dict, revision_ids: collections.abc.Iterable[str]) -> list[str]` 返回给定修订及其所有来源的去重 ID。遇到未知或已被替换的修订抛出 ValueError。

- `valid(state: dict, revision_id: str) -> bool` 仅当该修订和全部来源都是对应对象的最新修订时返回 True。

- `add(state: dict, key: str, value: Any, *, sources: collections.abc.Iterable[str] = (), metadata: dict | None = None) -> dict` 追加 JSON 值，返回新记录副本。sources 填本分区的修订 ID 列表。

## 独立分区示例

```python
from actrell.atoms import revisions

book = revisions.new()
spec = revisions.add(book, 'spec', 'v1')
draft = revisions.add(book, 'design', 'file', sources=[spec['id']])
revisions.add(book, 'spec', 'v2')
assert not revisions.valid(book, draft['id'])
```

```python
from actrell.atoms import revisions

log = revisions.new()
revisions.add(log, 'sample', 15, metadata={'unit': 'kg'})
assert revisions.current(log, 'sample')['value'] == 15
```

## 使用边界

每个独立账本各调一次 `new`。ID 形如 `spec@1`，只在生成它的分区内有意义，跨分区可能重名。`key` 要用非空白字符串，`metadata` 为 JSON 对象，`sources` 传 ID 序列。重复来源合并，未知、过期或直接或间接依赖本对象旧版的来源会触发 `ValueError`。同一对象迭代直接追加，可把前版标识记入元数据。`valid` 对未知 ID 也返回 False。
