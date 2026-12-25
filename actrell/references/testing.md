# 在临时项目验证，再登记到目标项目

## 准备独立项目

以下为 POSIX shell。把 `SKILL` 换成实际安装的绝对路径，从目标项目根目录开始。Python 脚本通过安装目录的父目录导入 `actrell`。CLI 自动处理导入路径。

```sh
TARGET="$PWD"
SKILL="$HOME/.agents/skills/actrell"
RUN="$SKILL/run"
TRIAL=$(mktemp -d)
mkdir "$TRIAL/actrell_architectures"
```

在临时目录写候选模块，连同所需的同包依赖保持原相对目录。以下可直接用[计数器](authoring.md)的 `counter.py` 和[组合示例](composition.md)的 `pair.py` 练习。实际项目换成自己的模块、参数、动作和业务断言。

```sh
trial() { "$RUN" --project "$TRIAL" --register actrell_architectures.pair "$@"; }
trial architectures paired-counts
trial activate paired-counts '{"start":1}'
```

把返回的 `instance_id` 赋给 `ID`。每次 CLI 调用是一个新进程，临时注册需重复提供。`--project` 和 `--register` 在子命令之前，执行选项跟在动作参数之后。

```sh
trial context "$ID"
trial describe "$ID" both
trial execute "$ID" both '{"amount":1}' --check
trial execute "$ID" both '{"amount":1}' --request-id step --expected-revision 1
trial execute "$ID" both '{"amount":1}' --request-id step --expected-revision 1
trial context "$ID"
```

预演返回 `changed=true`，正式写入后修订号为 2，重试返回 `reused=true`。最后一个进程读到主值 2、副值 1。

## 可复制的测试模板

保存为 `$TRIAL/test_project.py`。测试为每个用例分配独立临时目录，确保移到正式项目后测试实例仍然隔离。先用最小数据走通成功路径，再针对业务中最容易出错的条件造反例。校验失败前后的完整状态和修订号，避免只比较摘要。

```python
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from actrell import ExecutionOptions, InvalidRequest, InvalidState, RevisionConflict, Runtime, action
from actrell_architectures import pair


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.root = TemporaryDirectory()
        self.addCleanup(self.root.cleanup)

    def runtime(self):
        app = Runtime(self.root.name)
        app.register(pair)
        return app

    def rejected(self, item, error, name, params=None, **options):
        before = item.state, item.context()["revision"]
        with self.assertRaises(error) as failure:
            item.execute(name, params, options=ExecutionOptions(**options))
        self.assertIs(type(failure.exception), error)
        self.assertEqual((item.state, item.context()["revision"]), before)

    def test_progress(self):
        app = self.runtime()
        item = app.activate("paired-counts", {"start": 1})
        other = app.activate("paired-counts")
        self.assertIn("both", item.describe()["actions"])
        self.rejected(item, InvalidRequest, "both", {"amount": "1"})
        self.rejected(item, ValueError, "both", {"amount": 0})
        # 副计数先写入，主计数超限导致提交校验失败。
        self.rejected(item, ValueError, "both", {"amount": 3})
        before = item.state
        self.assertTrue(item.execute("both", options=ExecutionOptions(check=True))["changed"])
        self.assertEqual(item.state, before)
        opts = ExecutionOptions(request_id="once", expected_revision=1)
        self.assertEqual(item.execute("both", options=opts)["revision"], 2)
        self.assertTrue(item.execute("both", options=opts)["reused"])
        self.rejected(item, RevisionConflict, "both", expected_revision=1)
        reopened = self.runtime().open(item.id)
        self.assertEqual(reopened.execute("primary.read")["result"], 2)
        self.assertEqual(reopened.execute("extra")["result"], 1)
        self.assertEqual(other.execute("extra")["result"], 0)
        reopened.execute("both")
        self.assertNotIn("add_extra", reopened.describe()["actions"])
        self.rejected(reopened, InvalidState, "add_extra")

    def test_query_rejects_writes(self):
        @action(read_only=True)
        def faulty(state):
            state["value"] += 1

        app = self.runtime()
        app.register(SimpleNamespace(name="probe", version="1", description="测试只读限制",
                                     initial_state=lambda: {"value": 0}, actions=[faulty]))
        self.rejected(app.activate("probe"), InvalidState, "faulty")


if __name__ == "__main__":
    unittest.main()
```

```sh
PYTHONPATH="$(dirname "$SKILL")" python3 -B "$TRIAL/test_project.py"
```

按业务补充测试。多对象场景分别更新两个对象，核对相邻对象和另一实例。对只允许一次的动作，用全新请求再提交一次，确认业务拒绝。对换版流程，先为旧版提交部分输入，再换版，确认旧输入被拒、旧历史可查、新版从空白开始。让一个后续步骤在前面已有写入时抛错，验证整个动作回滚。重开后再执行下一步。

## 登记与正式接续

1. 测试通过后把候选模块和依赖复制到 `$TARGET/actrell_architectures/`，保留目录结构，先核对同名文件。把业务测试按目标项目惯例放入测试目录，从项目根以 `python3 -m unittest` 运行。临时实例留在 `$TRIAL`。
2. 用 `"$RUN" --project "$TARGET" --register actrell_architectures.pair architectures paired-counts` 预检尚未登记的模块。部件仅供导入时只登记父模块。已登记的模块直接执行下一步核对。
3. 合并目标项目原始 `.actrell/config.json`，向 `architectures.modules` 追加缺少的点分模块名，保留其他设置。用同目录临时文件替换，检测到并发修改时重新读取合并。空项目配置如下。

```json
{"architectures":{"modules":["actrell_architectures.pair"]}}
```

4. 去掉临时注册，验证自动加载和默认值。若失败，撤回本次配置增量并修正。用正式参数创建实例，保存返回的新 ID。已有实例用原 ID 继续。

```sh
"$RUN" --project "$TARGET" architectures paired-counts
"$RUN" --project "$TARGET" activate paired-counts '{"start":1}'
# 将返回的正式 ID 赋给 PROJECT_ID
"$RUN" --project "$TARGET" context "$PROJECT_ID"
```
