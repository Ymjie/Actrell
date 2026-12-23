# Trellis 接入说明

Trellis 2.0 的公共接口版本为 `1`。宿主提供当前主会话、LLM 与原生工具。每个目标选择一种组织架构，架构定义主角色及成员的权限和协作方法。应用提供业务材料、工具、约束与验收依据。跨应用传递使用带版本的产物引用。

[设计方案](DESIGN.md) · [开发进度与验收](PROGRESS.md) · [Codex 入口](hosts/codex/SKILL.md)

## 选择入口

```sh
bin/trellis --host codex discover
bin/trellis --host codex discover wai
bin/trellis --host codex describe wai:web-api-reporting
bin/trellis --host codex audit wai
```

| 已知信息 | 命令 | 返回内容 |
| --- | --- | --- |
| 只有目标 | `discover` | 宿主特性、应用、架构、成本、限制、默认值 |
| 应用 ID | `discover <应用> [--query 关键词]` | 公开能力、模块材料、可选任务和接入问题 |
| 模块或能力 ID | `describe <应用:模块[:能力]>` | 约束、格式、验收、可用性和资源名 |
| 材料名或模板名 | `read <应用:模块或任务ID> <名称> ...`、`export <ID> <资源名> --to <新文件>` | 按需读文本，原样复制模板，拒绝覆盖 |
| 已有实践 | `tasks`、`context <任务ID> [--role <角色>]` | 任务说明、工具、角色、材料与验收索引 |
| 已有目标 | `--goal <ID> context`、`status`、`resume` | 当前职责、进展、版本、需要核实的动作 |

`audit <应用>` 从模块目录的公开声明反查宿主发现结果。`missing` 是承诺公开但无法发现的 ID，`unavailable` 是已发现但当前条件下不可调用的 ID。`callable` 在激活前检查宿主与程序入口，在目标下还检查架构和身份。`verified` 及 `evidence` 来自该目标、对应版本、输入和产物仍有效的成功操作。材料与模板单独列出。`ok` 表示接入检查通过。文件内容与业务交付另按验收条件判断。

## 一个可以本地复现的目标

[测试夹具](tests/fixtures.py) 会在指定的空目录创建两份 CSV 和两个独立应用。下列命令从仓库根执行。`demo` 是新建的临时目录，`T` 只为缩短演示命令。

```sh
demo=$(mktemp -d)
runtime/python/bin/python3 -IBS -c 'import sys, pathlib; sys.path.insert(0,"trellis/tests"); import fixtures; fixtures.project(pathlib.Path(sys.argv[1]))' "$demo"
T() { bin/trellis --host codex --project "$demo" "$@"; }
T discover
T discover lists
T describe sheets:files:render
T activate --outcome '合并清单' --architecture solo --persist
```

把返回的 `goal_id` 赋给 `G`。应用未注册预设任务。第一项能力读取两份原件，将保留来源的表格交给第二项能力。

```sh
T --goal "$G" add-input a "$demo/A.csv" --format csv/v1
T --goal "$G" add-input b "$demo/B.csv" --format csv/v1
T --goal "$G" invoke lists:files:merge --operation join --input a=a@1 --input b=b@1 --output table=merged.json
T --goal "$G" invoke sheets:files:render --operation xlsx --input table=table@1 --output book=delivery.xlsx
T --goal "$G" artifacts
T --goal "$G" audit sheets
T --goal "$G" status
```

打开 `artifacts` 返回的 `book@1` 文件。确认清单页有 3 个编号，02 的来源包含 A 第 2 行和 B 第 1 行，03 的两个负责人和来源均可见。核实后记录用户目标和两个应用附加的条件。

```sh
T --goal "$G" evidence '合并清单' --basis '清单页有三个编号，03 标记为冲突' --ref book@1
T --goal "$G" evidence '各行来源可追溯' --basis '核对 A 三行与 B 两行，五个来源均保留' --ref book@1
T --goal "$G" evidence '回读工作簿并核对内容' --basis '清单页四行含表头，编号前导零和丙、丁均保留' --ref book@1
T --goal "$G" finish --check --deliver book@1
T --goal "$G" finish --deliver book@1
```

`activate` 的 `--criterion`、`--constraint`、`--require` 可以重复，分别指定验收条件、文字约束和架构特性。省略条件时使用目标原文。架构选择依次采用 `--user-architecture`、模型给出的 `--architecture`、项目默认值、`--application` 指向的旧配置。只有一种可用架构时支持自动选择。模型可以在激活前重新选择。激活后项目默认值变化仅影响新目标。

- 短目标省略 `--persist`，由宿主在每次 `--goal -` 时通过标准输入回传最近一次带 `state` 的完整响应。持久化目标适合多进程、委派和恢复。
- `--workspace` 指定授权工作目录，默认为项目的 `work/<目标ID>/`。文件名和目录由模型根据业务要求选择。原件从 `add-input` 指定的路径读取。`publish <名称> <工作区内文件> --format <格式> --source <引用>` 记录宿主直接完成的产物。`decide <理由>` 保存判断。临时处理使用同一组输入、工作区和验收条件。
- 同一名称登记新版原件时，依赖旧引用的结果和复核会过期。原文件内容变化时 `resume` 也能识别。更新产物使用新路径和原名，例如 `--output table=merged-v2.json` 生成 `table@2`。`--output table=other=copy.json` 指定另一个产物名。
- `finish --check` 只做预检。缺口返回退出码 1。每项条件须有可追溯的当前依据，交付版本须关联证据。`block <缺口与恢复条件>` 记录阻断。`cancel <原因>` 停止新工作，在途会话与操作核实后再次执行取消，释放协作资源。

## 接入应用

项目默认发现 `apps/*/application.json`。目录与 ID 可以不同。下例的模块目录是 `apps/publishing/modules/editorial/`。

```json
{"schema_version":1,"trellis_api":1,"version":"1.0","id":"publishing","modules":"modules","summary":"本地稿件统计"}
```

模块的 `module.json` 可以只声明材料、资源或能力。`entry` 和 `tasks` 用于附加预设任务。任务的 `tools` 引用模块已发布的 ID。旧版任务独有的 `catalogs` 继续限定在任务范围内。

```json
{
  "schema_version": 1,
  "summary": "英文稿件词数",
  "catalogs": ["tools.json"],
  "policies": ["保留原稿"],
  "acceptance": ["核对词数和稿件版本"]
}
```

在模块下建立 `tools.json`。目录中的条目默认公开，`public: false` 保留内部使用。`requires` 是宿主依赖，`features` 是架构特性，例如 `["independent-review"]`。`policies` 和 `acceptance` 由应用、模块、能力逐级补充。`input` 与 `output` 映射端口名到格式标识，字符串含版本并按完整值匹配。字段含义与转换由应用解释。

```json
{
  "schema_version": 1,
  "capabilities": [{
    "id": "count", "version": "1.0", "public": true,
    "title": "统计词数", "summary": "统计本地英文稿件的词数",
    "questions": ["稿件有多少个词"], "limits": "以空白分词",
    "input": {"draft": "text/v1"}, "output": {"count": "number/v1"},
    "effect": "local-files", "default_timeout_seconds": 10,
    "argv": ["{python}", "{root}/count.py"]
  }]
}
```

`count.py` 可以只依赖端口环境变量。

```python
import os
from pathlib import Path

text = Path(os.environ["TRELLIS_INPUT_DRAFT"]).read_text(encoding="utf-8")
Path(os.environ["TRELLIS_OUTPUT_COUNT"]).write_text(str(len(text.split())), encoding="utf-8")
```

```sh
bin/trellis --app apps/publishing check
bin/trellis --host codex describe publishing:editorial:count
bin/trellis --host codex --goal "$G" invoke publishing:editorial:count --input draft=draft@1 --output count=words.txt
```

- 工具使用模块内脚本 `{python}` + `{root}/...` 或本地可执行启动器 `{root}/bin/...`。支持 `offline` 和 `local-files`。额外参数跟在 `--` 后。宿主执行文件、网络与进程权限限制。项目只安装可信的本地实现。
- `TRELLIS_INPUT_<端口>`、`TRELLIS_OUTPUT_<端口>` 为绝对路径，端口大写并把连字符换成下划线。目标调用提供 `TRELLIS_GOAL`、`TRELLIS_INSTANCE`、`TRELLIS_ACTOR`、`TRELLIS_OPERATION`。旧的 `TRELLIS_ROOT`、`TRELLIS_APP`、`TRELLIS_MODULE`、`TRELLIS_TASK`、`TRELLIS_RUN_DIR` 与 `TRELLIS_ARCHITECTURE` 仍可用。
- 模块 `materials` 是名称到相对文件的映射，`resources` 为模板路径列表，按 `resource-1` 等名称访问。任务有自己的 `guide`、`acceptance` 和 `resources`。旧模块的 `roles` 为必需映射，`role_templates` 仅公开当前架构可提供的可选角色。挂接新应用无需更改宿主 Skill。

## 接入架构和宿主

项目使用 [.trellis/config.json](../.trellis/config.json) 设置默认值。`apps` 和 `architectures` 可指向独立应用根与额外架构根，路径相对项目或使用绝对路径。`settings.<架构>` 是实例设置，`hosts.<宿主>.available` 限制可用特性。`legacy_settings.<应用>.<架构>` 只服务旧命令。可独立复制 `trellis/`，使用 `python3 -IBS /path/to/trellis --host codex --project /path/to/project discover`。本项目的 `bin/trellis` 使用 `runtime/python`，可通过 `TRELLIS_PYTHON` 选择兼容解释器。运行条件为 Python 3.12 与 POSIX 文件锁。

在架构根下增加 `coordinator/architecture.json` 和相应角色说明。这个例子只允许主角色组织并验收，成员实施。

```json
{
  "schema_version": 1, "trellis_api": 1, "version": "1.0",
  "title": "协调式", "main": "main.md", "roles": {"worker": "worker.md"},
  "features": ["delegation"], "requires": ["delegation"],
  "permissions": {
    "main": ["manage", "delegate", "bind", "control", "receive", "finish"],
    "worker": ["invoke", "publish", "export"]
  }
}
```

- `main`、`roles`、`protocol`、`handoff` 指向架构内的说明文件。`identities` 将多个角色模板映射到同一身份。有 `permissions` 时只允许列出的动作。`feature_requires` 给可选特性增加宿主依赖。声明各自的版本，接口不兼容时接入失败。
- 需要动态策略时声明 `"driver":"driver.py"` 并实现 [Implementation(Driver)](architecture.py)。`authorize` 可拒绝拟议动作，`prepare` 补充分工数据，`validate` 检查真实回复，`observe` 处理状态变化，`gaps` 给出结束缺口。`workspace` 实现 `work`，`commands` 注册 `coord` 命令，`services` 暴露可选的进程内服务。实例私有状态放在 `self.directory` 下，由架构解释和控制可见性。
- [shared-work](architectures/shared-work/architecture.json) 允许主角色参与实施、协调与裁决。成员可以自行认领、沟通和提出异议，`settings.shared-work.member_delegation` 默认关闭。`max_members` 可限制在途委派。`solo` 只提供主角色。协作命令和原生会话操作见[会话说明](hosts/codex/references/sessions.md)。
- 在 `trellis/hosts/<宿主>/adapter.py` 声明 `TRELLIS_API = 1`。`spawn(request)`、`control(session_id, action, **options)`、`native_goal(action, objective)` 按需实现，返回 `tool`、`arguments`。`FEATURES` 可补充宿主特性。宿主通过全局 `--available offline,local-files,...` 报告当前能力，项目设置和激活时权限共同限定上限。宿主实际执行调用并交回真实标识。参考 [Codex 适配器](hosts/codex/adapter.py)。

## 恢复与兼容

`.trellis/goals/<ID>/goal.json` 记录目标、输入、应用版本、架构实例、决定和证据。`architecture/<实例ID>/` 属于本次架构。`artifacts` 可独立读取产物索引。每次变更按目标加锁并原子替换，可在子命令之前传 `--revision N` 拒绝过期写入。执行程序时释放锁，同一目标内按操作 ID 预留输出。`resume` 核对结果记录、版本、输入和产物。传入多次 `--live-session` 或 `--no-live-sessions` 复核真实会话，缺失会话保留待核实。确认未知操作已停止后，`abandon <操作ID> --reason <依据>` 释放预留，重新执行使用新的操作 ID。

原任务命令 `list`、`run`、`command` 保持按任务解析。旧无状态委派 `assignment` 通过标准输入把请求传给 `bind`、`session` 和 `handoff`。持久目标使用 `delegate` 与 `--assignment <委派ID>`，以目标记录为准。`--app` 是应用开发和兼容接口。

```sh
runtime/python/bin/python3 -IBS -m unittest discover -s trellis/tests -v
```
