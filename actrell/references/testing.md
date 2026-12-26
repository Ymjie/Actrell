# 在空项目验证

使用 Python 3.10+。以下示例从 Skill 父目录运行，或将父目录加入 PYTHONPATH。把[创作示例](authoring.md)的原文、提取定义换成自己的内容，可用于任一架构的独立验收。

```python
import os
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from actrell import ExecutionOptions, Runtime

with TemporaryDirectory() as project, TemporaryDirectory() as home, patch.dict(os.environ, ACTRELL_HOME=home):
    directory = Path(home, "architectures/handoff")
    directory.mkdir(parents=True)
    (directory / "ARCHITECTURE.md").write_text("核对遗漏后提交交接说明。", encoding="utf-8")
    runtime = Runtime(project, config={"storage": {"backend": "sqlite"}})
    info = runtime.architectures("handoff")
    definition = {"goal": "交接", "basis": ["核对遗漏"], "rules": ["核对遗漏"],
                  "open": True}
    item = runtime.activate("handoff", {}, definition=definition, version=info["version"])
    item.propose({"kind": "finish", "objective": "确认交接事项",
                  "submission": {"note": {"type": "string", "minLength": 1}}})
    item.advance()
    claim = item.claim(by="值班人")["works"][0]["claim"]
    saved = item.memory(content="待交付")
    resumed = Runtime(project).open(item.id)
    assert resumed.memory(saved["memory_id"])["content"] == "待交付"
    resumed.submit(claim, {"note": "门卡已转交"}, options=ExecutionOptions(request_id="handoff"))
    resumed.propose({"delivery": {"results": ["R1"], "rationale": "交接已核对"}})
    assert resumed.advance(options=ExecutionOptions(check=True))["would_complete"]
    assert resumed.advance()["completed"]
```

用 file 和 sqlite 各建一个临时项目。验证错误字段路径、修正、重复请求和修订冲突。新增约束时先记录旧 ID，修改后重新提取，同一个越界请求在新实例中应被拒绝，旧 ID 继续使用原快照。检查内核返回的角色、材料、引用和缺口是否足够让另一个会话接手。正式使用时把验证过的架构目录放入个人架构库，再由宿主提取和启动。
