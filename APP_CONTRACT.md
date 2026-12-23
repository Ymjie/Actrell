# Trellis 应用开发规范 · API 1

应用对宿主的交付物是可以独立理解和执行的能力契约。宿主从 `discover`、`describe`、`read`、`export` 和 `invoke` 获得执行业务需要的信息。开发时用严格检查验证声明，再在空项目里按公开接口跑通一个样例。

## 创建与检查

从已安装 Trellis 的项目根目录执行。独立检出时将仓库目录命名为 `trellis`，把 `bin/trellis` 换成 `python3 -IBS /path/to/trellis --project /path/to/project`。

```sh
bin/trellis init-app publishing --module articles
bin/trellis --app apps/publishing --architecture solo check --strict
bin/trellis --app apps/publishing --architecture shared-work check --strict
bin/trellis --host codex discover publishing
bin/trellis --host codex discover publishing:articles
bin/trellis --host codex describe publishing:articles:count-lines
bin/trellis --host codex read publishing:articles:count-lines formats
```

生成器读取项目配置的应用目录。已有 ID 或目录会被拒绝。生成的[示例模块](starter/module.json)可以直接运行。新项目通过 `activate --outcome '核对文稿行数' --architecture solo --persist` 取得目标 ID。以下命令中的 `G` 为该 ID，`draft.txt` 为一份本地原稿。

```sh
bin/trellis --host codex --goal "$G" add-input note draft.txt --format text/v1
bin/trellis --host codex --goal "$G" invoke publishing:articles:count-lines --input document=note@1 --output result=lines.json
bin/trellis --host codex --goal "$G" audit publishing
```

## 推荐目录与所有权

```text
apps/<app>/
  application.json
  modules/<module>/
    module.json
    capabilities/public.json
    references/formats.md     可选领域说明
    scripts/
    entry.md                 有预设任务时提供
    assets/                  按需提供的只读资源
  contracts/formats.json     应用内共享的公开数据格式
  tests/                     通过宿主接口验收
```

物理模块目录由 `application.json.modules` 指定。业务数据处理、跨期比较、内容判定和验收要求归应用。目标选择、角色权限和协作规则归架构。宿主原生行为归适配器。跨模块用版本化端口传产物。业务程序不读取 Trellis 状态目录，也不导入另一个模块的内部实现。

## 声明要求

| 位置 | 开发约定 |
| --- | --- |
| 应用 | 有文件端口时用 `contracts` 指定[格式声明文件](starter/formats.json)。声明 `schema_version: 1`、`trellis_api: 1`、`version`、`id`、`summary` 和 `modules`。`policies` 只放全应用通用约束。组织架构与运行设置由项目和目标提供。 |
| 模块 | 同样声明结构版本、接口版本、发布版本和摘要。`catalogs` 指向能力目录，`materials` 为材料别名到模块内文件的映射。`resources` 用于模板等只读资源。业务角色用可选 `role_templates`。 |
| 能力 | 声明稳定 ID、发布版本、标题、摘要、适用问题、限制、效果、超时、入口、输入和输出。模块或能力需给出验收条件。无输入或无输出用 `{}`。程序入口为模块内脚本或可执行文件。详见[示例目录](starter/capabilities/public.json)。 |
| 格式 | 每个公开端口的格式名为 `名称/v正整数`。应用契约为每个格式定义 `media_type`、`summary` 和 `example`。Trellis 自动装配当前能力的格式。可选的 `module.json.formats` 将格式名映射到深层材料别名。 |
| 可选任务 | `tasks` 可省略。提供任务时声明模块 `entry`，任务用 `title`、`guide`、`acceptance`、`resources` 和 `tools` 引用材料和能力。纯资料任务标记 `tools: []`。任务 ID 和能力 ID 分开命名。 |

## 渐进式接口

1. `discover` 读应用与架构摘要。`discover <应用>` 列出能力用途、角色可用性和任务索引。
2. `discover <应用:模块>` 或 `discover <应用> --query 关键词` 用于比较端口、限制和材料索引。该阶段无需取业务文档。
3. `describe <能力ID>` 返回该能力涉及的 `contracts`、`parameters`、角色可用性、约束和验收。声明 `parameters` 时按参数名提供 `summary`、字符串 `example` 和可选布尔值 `required`。宿主以 `--param name=value` 传递，框架校验后转换成工具参数。公开接口按字段白名单返回，内部启动命令由模块维护。
4. `invoke` 接收带版本的产物，应用负责解析业务内容。领域依据与可编辑模板通过 `read` 和 `export` 单独取用。访问应用实现只属于开发工作。

## 执行与验证

- 按完整格式 ID 对接。程序通过 `TRELLIS_INPUT_<端口>` 和 `TRELLIS_OUTPUT_<端口>` 获得路径。变量名大写，连字符替换为下划线。写入全新输出，校验失败时返回非零。升级不兼容的数据格式时发布新格式 ID。能力行为改变时更新发布版本。
- `check --strict` 在兼容性检查上增加[应用开发规则](app_contract.py)，检查声明完整性、资料引用、格式名、版本和任务边界。旧应用可先用 `check` 定位兼容问题。检查只验证声明与入口。格式文档是否足以独立使用、业务结果是否正确由运行验收验证。
- 每个公开能力至少用有效输入和错误输入各验证一次，回读交付物。用干净的宿主会话检查能否从目标找到材料、组合能力、判断结果。缺失字段或示例回到模块契约修正。`audit` 的 `verified` 必须能追到当前目标的实际成功操作。
- 只将有权公开的材料和资源列入声明。`read` 可接受模块、公开能力和任务 ID，同名时任务材料优先。二进制模板用 `export` 取副本。直接读取私有脚本或母版视为接入验收失败。
