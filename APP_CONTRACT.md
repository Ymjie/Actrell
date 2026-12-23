# Trellis 应用开发规范 · 应用结构 2，公共 API 1

Trellis 负责发现应用、装配接口、校验调用和登记产物。应用作者维护公开的业务契约和私有的执行绑定。宿主按完整能力 ID 调用，所需信息由 `describe` 或 `context` 的 `interfaces` 字段提供。一个新应用应当能在空项目里仅凭这些返回值处理示例输入。

## 创建与验收

从项目根执行。独立检出时把 `bin/trellis` 换成 `python3 -IBS /path/to/trellis --project /path/to/project`。生成器遵守项目配置的应用目录，拒绝覆盖已有应用或同名目录。

```sh
bin/trellis init-app publishing --module articles
bin/trellis --app apps/publishing --architecture solo check --strict
bin/trellis --host codex discover publishing
bin/trellis --host codex describe publishing:articles:count-lines
bin/trellis --host codex activate --outcome '核对文稿行数' --architecture solo --persist
```

准备 UTF-8 文件 `draft.txt`，把上一步的 `goal_id` 赋给 `G`。以下请求来自 `describe` 返回的 `request_schema.examples[0]`。使用真实数据时按 `add-input` 的返回值替换示例引用。

```sh
bin/trellis --host codex --goal "$G" add-input source-document draft.txt --format text/v1
bin/trellis --host codex --goal "$G" invoke publishing:articles:count-lines --operation count --request '{"input":{"document":"source-document@1"},"output":{"result":"result.json"}}'
bin/trellis --host codex --goal "$G" artifacts
bin/trellis --host codex --goal "$G" audit publishing
```

若使用 `contracts["text/v1"].example` 作为原稿，结果为 `{"lines": 2}`。核对 `operation.status`、`operation.outputs.result.ref` 和 `format`。用该引用在 `artifacts` 中定位文件，或直接传给下一项接收 `line-count/v1` 的能力。同一目标下重发相同操作 ID 和相同请求可复用回执。

## 应用布局

```text
apps/<app>/
  application.json                    应用版本、模块 ID 清单和通用约束
  contracts/formats.json              有文件端口时必需
  modules/<module>/
    module.json                       模块版本、目录、材料别名和可选任务
    capabilities/public.json          可调用能力的公开契约
    bindings.json                     能力 ID 到本地程序的私有绑定
    scripts/                          业务实现和私有依赖
    references/                       可选的公开领域材料
    assets/                           可选的只读模板
    entry.md                          显式登记的可选任务说明
  tests/                              宿主接口回归
```

`application.json` 中的 `modules` 是唯一注册清单。新增模块时先准备完整目录，再将 ID 加入数组。例如增加排版模块后，可按以下方式发布。

```json
{
  "schema_version": 2,
  "trellis_api": 1,
  "id": "publishing",
  "version": "1.1.0",
  "summary": "统计文稿行数，制作排版副本。",
  "modules": ["articles", "layout"],
  "contracts": "contracts/formats.json"
}
```

- 应用 ID、模块 ID、能力 ID、端口和参数名用小写字母、数字及分隔用的单个连字符。模块根默认为 `modules/`。迁移已有安装时，可用 `module_root` 指定应用下的一级目录名。未登记模块在发现、直接寻址、材料读取与调用时均不可见。
- 应用和[模块](starter/module.json)均声明 `schema_version` 为 2、`trellis_api` 为 1，以及非空 `version` 和 `summary`。应用级 `policies` 合并到模块和能力。架构和运行设置由项目与目标决定。模块可用 `role_templates` 映射可选角色。
- 发布程序的模块将 `catalogs` 设为 `["capabilities/public.json"]`。纯资料模块可省略公开目录和执行绑定。任务由 `tasks` 按名称声明，包含 `title`、`tools` 和可选的 `guide`、`acceptance`、`resources`。工具列表只引用同模块的公开能力 ID。空数组表示 `reference_only`。任务和能力使用不同 ID。
- `materials` 将材料名映射到 `references/` 中的文本，任务的 `guide` 和 `acceptance` 也在该目录下。`resources` 列出 `assets/` 中的资源。模块用 `entry` 显式选择 `entry.md`。框架按解析后的实际路径核对目录。可选的 `formats` 将格式 ID 映射到材料名。

## 公开契约和私有绑定

[公开目录](starter/capabilities/public.json)的 `schema_version` 为 2。`capabilities` 中每项都要声明 `id`、`version`、`title`、`summary`、`questions`、`limits`、`effect`、`default_timeout_seconds`、`input` 和 `output`。模块或能力须提供 `acceptance`。按需提供 `policies`、`requires`、`features` 和 `parameters`。

- `input`、`output` 是端口名到格式 ID 的映射，空端口组写 `{}`。格式为 `名称/v正整数`。[格式表](starter/formats.json)使用结构版本 1，按格式声明 `media_type`、`summary` 和 `example`。每个端口都有完整契约，调用方可以从中取得数据含义与样例。
- `parameters` 按参数名声明非空字符串 `summary`、`example` 和可选布尔值 `required`。例如 `{"edition":{"summary":"版次","example":"spring","required":true}}`。端口值与参数值均为非空字符串。
- [私有绑定](starter/bindings.json)使用结构版本 1，`handlers` 的键必须与公开能力 ID 一一对应。每个绑定含 `argv` 数组。Python 入口形如 `["{python}", "{root}/scripts/count.py"]`，也可绑定 `scripts/` 下的本地可执行文件。固定参数由绑定提供，历史目录命令可单设 `legacy_argv`。私有工具留在应用内部。

## 宿主调用

1. `discover` 返回应用与架构摘要。`discover <应用>` 列出能力与任务，`discover <应用:模块>` 或 `--query` 比较端口、效果与限制。
2. `describe <应用:模块:能力>` 返回 `contracts`、约束、验收、可用性和 `request_schema`。这个 JSON Schema 从同一份端口和参数声明生成。任务的 `context` 和受委派成员的 `context` 按完整 ID 提供 `interfaces`。需要额外业务依据时再按别名 `read`，取模板用 `export`。
3. `invoke <能力ID> --request '<JSON>'` 接收 `input`、`output` 和 `parameters` 三组映射。输入为登记过的版本引用，输出为工作区内的新文件，允许 `产物名=文件名`。也可以逐项使用 `--input`、`--output` 和 `--param`。两种写法互斥，统一校验权限、格式、端口、参数和输出范围。结构 2 的目标调用拒绝透传原始命令行参数。
4. [应用程序](starter/scripts/count.py)通过 `TRELLIS_INPUT_<端口>`、`TRELLIS_OUTPUT_<端口>` 取得文件路径。变量名大写，连字符转下划线。命名参数通过 `--名称=值` 传入。应用负责校验数据、保护原件、写入全新文件。失败时退出码为非零。Trellis 核实全部输出和来源后签发版本引用。

## 能力效果

`effect` 描述调用范围。`offline` 和 `local-files` 对应本地宿主特性。`network-read`、`network-active` 和 `network-probe` 分别表示读取网络资源、与网络应用开展受约束交互和主动探测网络端点。应用在 `limits`、`policies` 与参数约束中说明目标、方法和预算。

网络效果仅用于公开描述和操作记录，无需通过 `--available` 报告。额外的宿主依赖用 `requires` 声明，架构特性用 `features` 声明。

## 迁移与检查

- 结构 1 的旧应用保留兼容加载和 `check`。迁移时把应用、模块和公开目录一起升级到结构 2。原 `modules` 目录名移到 `module_root`，将 `modules` 改为 ID 数组。提取每项的 `argv` 和 `legacy_argv` 到 `bindings.json`，任务按 `tools` 引用能力。原先通过 `SKILL.md` 提供的必要信息应进入公开契约。补充材料按名称注册。
- `check --strict` 核对现行布局、未登记模块、字段、绑定、格式、材料、入口和任务引用。`audit <应用>` 从公开目录反查宿主能发现和调用的能力。带目标时 `verified` 要能追溯到该版本的成功操作和有效产物。接入检查期间只解析声明、检查文件和入口。
- 用干净项目从公开接口测试有效输入与错误输入，核对实际产物及失败回执。示例见[接口回归](tests/test_app_contract.py)。缺少执行依据时，修正公开契约。业务行为变化时更新发布版本，格式不兼容时发布新格式 ID。
