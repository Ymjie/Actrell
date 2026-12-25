# 从需求到运行：版本化交付审批

交付包引用一份来源，每次换版保留历史、重新送审。名单中每人每版只能表态一次。全员通过后，发布时同时登记内容核验和交付核验，两份凭据缺一不可。发布过的版本只读。这里记录调用者核实过的凭据和发布决定，实际文件、身份和外部发布由调用者处理。

## 从约束推导状态

| 需求 | 状态分区 | 选择理由 |
| --- | --- | --- |
| 保留交付物及确切来源 | `book` 中的来源和 package | [revisions](../../atoms/revisions.md) 按对象追加，凭 ID 引用来源。历史链与来源关系分开。 |
| 每版重新收齐 | `opinions[版本 ID]` | [collection](../../atoms/collection.md) 固定名单、拒绝重复、发布时封存。 |
| 草稿、待审批、已发布 | `flow` | [transitions](../../atoms/transitions.md) 以同一套规则决定可用性和执行。 |
| 两种核验各留历史 | `content`、`delivery` | 同一项目架构挂载两次，分别改名。只有父动作封存后、发布前才允许部件写入。 |

| 动作 | 前提 | 结果 |
| --- | --- | --- |
| `revise` | 任意阶段，来源和交付物非空 | 新建草稿与独立收集分区，旧版只保留历史 |
| `submit` | 当前草稿 | 转入待审批 |
| `decide` | 当前待审版本、名单内且尚未提交 | 提交通过或拒绝。被否决时可改版重送 |
| `publish` | 当前待审版本全员通过 | 封存、写两份核验、完成发布，任一步失败全部回滚 |
| `history`、`content_log`、`delivery_log` | 任意阶段 | 查询版本、意见或分区凭据 |

在临时项目根目录保存以下三个文件。验证后按[测试指南](../testing.md)将两个模块放入目标项目同名目录，测试放入项目测试目录。在 `.actrell/config.json` 的 `architectures.modules` 登记 `actrell_architectures.release`。

## actrell_architectures/verification.py

```python
from actrell import action

name = "verification"
version = "1.0"
description = "为每个版本登记一份核验凭据。"
instructions = "用 record 登记已核实的凭据，log 查历史。"


def initial_state(label: str):
    return {"label": label, "proofs": {}}


@action
def record(state, target: str, proof: str):
    """按版本登记非空凭据。"""
    if not proof.strip() or target in state["proofs"]:
        raise ValueError(f"invalid or repeated proof for {state['label']}")
    state["proofs"][target] = proof
    return target


@action(read_only=True)
def log(state):
    """查看本项核验的凭据。"""
    return state["proofs"]
```

## actrell_architectures/release.py

```python
from actrell import action
from actrell.atoms import collection, revisions, transitions
from actrell.composition import Composition, Part
from . import verification

name = "release-approval"
version = "1.0"
description = "每版送审，全员通过并登记双重核验后发布。"
instructions = "submit 送审，decide 逐人登记，publish 提供两份凭据。修订用 revise。"


def current(state):
    return revisions.current(state["book"], "package")["id"]


def inbox(state):
    return state["opinions"][current(state)]


def unanimous(entries):
    return all(entries.values())


def rules(state):
    def approved(flow):
        return collection.ready(inbox(state), unanimous)

    return {"draft": {"submit": "pending"}, "pending": {"publish": ("published", approved)}}


def can_submit(state):
    return transitions.can(state["flow"], rules(state), "submit")


def can_publish(state):
    return transitions.can(state["flow"], rules(state), "publish")


def can_record(state):
    return can_publish(state) and inbox(state)["sealed"]


def check_part(prefix):
    return Part(verification, "1.0", writable=can_record,
                exports={"record": prefix + "_record", "log": prefix + "_log"},
                instructions=f"用 {prefix}_log 查看核验记录。")


composition = Composition(content=check_part("content"), delivery=check_part("delivery"))


def new_draft(state, artifact, source):
    if not artifact.strip() or not source.strip():
        raise ValueError("missing artifact or source")
    book = state["book"]
    origin = revisions.add(book, "source", source)
    row = revisions.add(book, "package", artifact, sources=[origin["id"]])
    state["opinions"][row["id"]] = collection.new(state["reviewers"])
    state["flow"] = transitions.new("draft")
    return row["id"]


def initial_state(reviewers: list[str], artifact: str, source: str):
    state = {"reviewers": reviewers, "book": revisions.new(), "opinions": {},
             "content": {"label": "content"}, "delivery": {"label": "delivery"}}
    new_draft(state, artifact, source)
    return state


def context(state):
    return {"target": current(state), "stage": state["flow"]["status"],
            "progress": collection.progress(inbox(state)), "can_publish": can_publish(state)}


def validate(state):
    key = current(state)
    if not revisions.valid(state["book"], key):
        raise ValueError("outdated source")
    published = state["flow"]["status"] == "published"
    if published != inbox(state)["sealed"]:
        raise ValueError("inconsistent publication")
    for part in ("content", "delivery"):
        if published != (key in state[part]["proofs"]):
            raise ValueError("inconsistent proof")


def require_current(state, target):
    if target != current(state):
        raise ValueError("stale target")


@action(group="交付")
def revise(state, artifact: str, source: str):
    """开启新草稿，保留旧版本。"""
    return new_draft(state, artifact, source)


@action(group="交付", available=can_submit)
def submit(state, target: str):
    """将当前草稿送审。"""
    require_current(state, target)
    return transitions.apply(state["flow"], rules(state), "submit")


def missing(state):
    return collection.missing(inbox(state))


def accepting(state):
    return state["flow"]["status"] == "pending" and bool(missing(state))


def sample(state):
    return [{"target": current(state), "person": missing(state)[0], "agree": True}]


@action(group="审批", available=accepting, examples=sample)
def decide(state, target: str, person: str, agree: bool):
    """登记一名审批人的真实意见。"""
    require_current(state, target)
    return collection.put(inbox(state), person, agree)


@action(group="交付", available=can_publish)
def publish(state, target: str, content_proof: str, delivery_proof: str):
    """封存本版意见并登记两项核验。"""
    require_current(state, target)
    collection.seal(inbox(state), unanimous)
    composition.call(state, "content_record", target=target, proof=content_proof)
    composition.call(state, "delivery_record", target=target, proof=delivery_proof)
    return transitions.apply(state["flow"], rules(state), "publish")


@action(read_only=True)
def history(state):
    """查看各版交付物、来源、审批意见与发布标记。"""
    return {"records": revisions.history(state["book"]), "opinions": state["opinions"]}
```

## test_release.py

```python
from tempfile import TemporaryDirectory
from actrell import ExecutionOptions, InvalidState, Runtime
from actrell_architectures import release


trial = TemporaryDirectory()


def runtime():
    app = Runtime(trial.name)
    app.register(release)
    return app


item = runtime().activate("release-approval", {"reviewers": ["A", "B"], "artifact": "p1", "source": "s1"})


def rejected(error, action, **params):
    before = item.state, item.context()["revision"]
    try:
        item.execute(action, params)
    except error as failure:
        assert type(failure) is error
        assert (item.state, item.context()["revision"]) == before
    else:
        raise AssertionError(action)


first = item.context()["context"]["target"]
item.execute("submit", {"target": first})
example = item.describe("decide")["examples"][0]
item.execute("decide", example)
rejected(ValueError, "decide", **example)
item.execute("decide", {"target": first, "person": "B", "agree": False})
assert "publish" not in item.describe()["actions"]
second = item.execute("revise", {"artifact": "p2", "source": "s2"})["result"]
item.execute("submit", {"target": second})
assert item.context()["context"]["progress"]["missing"] == ["A", "B"]
rejected(ValueError, "decide", **example)
proofs = {"target": second, "content_proof": "scan-2", "delivery_proof": "receipt-2"}
for person in ["A", "B"]:
    rejected(InvalidState, "publish", **proofs)
    item.execute("decide", {"target": second, "person": person, "agree": True})
rejected(InvalidState, "content_record", target=second, proof="early")
rejected(ValueError, "publish", **{**proofs, "target": first})
# 第二个部件拒绝空凭据，核对封存和第一个部件的写入都已回滚。
rejected(ValueError, "publish", **{**proofs, "delivery_proof": ""})
before = item.state
revision = item.context()["revision"]
assert item.execute("publish", proofs, options=ExecutionOptions(check=True))["changed"]
assert item.state == before
opts = ExecutionOptions(request_id="release-2", expected_revision=revision)
assert item.execute("publish", proofs, options=opts)["result"] == "published"
item = runtime().open(item.id)
assert item.execute("publish", proofs, options=opts)["reused"]
assert item.context()["revision"] == revision + 1
assert item.execute("content_log")["result"] == {second: "scan-2"}
assert item.execute("delivery_log")["result"] == {second: "receipt-2"}
assert item.execute("history")["result"]["opinions"][first]["entries"]["B"] is False
rejected(InvalidState, "decide", target=second, person="A", agree=False)
rejected(InvalidState, "publish", **proofs)
print(item.id, second, item.context()["context"]["stage"])
trial.cleanup()
```

## CLI 复验

在临时项目根目录，`SKILL` 指向解压后的 `actrell` 绝对路径。运行测试会打印实例 ID 和 `package@2 published`。下面再用单人名单创建一个独立实例，把新 ID 赋给 `ID`。

```sh
PYTHONPATH="$(dirname "$SKILL")" python3 -B test_release.py
run() { "$SKILL/run" --project "$PWD" --register actrell_architectures.release "$@"; }
run architectures release-approval --dev
run activate release-approval '{"reviewers":["A"],"artifact":"p1","source":"s1"}'
```

```sh
run execute "$ID" submit '{"target":"package@1"}'
run describe "$ID" decide
run execute "$ID" decide '{"target":"package@1","person":"A","agree":true}'
run execute "$ID" publish '{"target":"package@1","content_proof":"scan","delivery_proof":"receipt"}' --expected-revision 3 --request-id first
run context "$ID"
```

最后一次查询在新进程重开实例，预期 `revision=4`、`context.stage=published`。下一版用 `revise` 传 `artifact`、`source`，按返回的新 ID 重新送审。正式项目配置生效后去掉 `--register`。
