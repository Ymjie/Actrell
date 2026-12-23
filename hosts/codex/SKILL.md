---
name: trellis
description: 通过 Trellis 完成项目业务，包括整理已有清单、对比历史资料、生成报告与台账，或使用已安装应用的资料、模板和工具。用于组合能力、选择协作架构、接续目标和核对原生会话交接。
---

# Trellis

主会话与子会话处理项目业务的唯一入口是 `bin/trellis --host codex`。应用源码、脚本、母版、运行时和目标内部状态只由 Trellis 解析。业务执行期间禁止直接搜索、打开或运行这些内部文件。可用宿主工具操作用户给出的站点和输入、登记的工作副本与交付物。修改框架或应用的开发任务从项目开发说明进入。

## 按目标推进

- 收到带 `--project`、`--goal` 或 `--as` 的委派，沿用给出的完整命令前缀。先取 `context`，依照当前职责、输入、输出范围和验收条件回答。独立复核先看原始依据。
- 新目标按需用 `discover` 查看应用、架构和宿主支持。用 `discover <应用> [--query 关键词]` 查看能力、资料和可选任务。已知能力可直达 `describe <应用:模块:能力>`。按用户想要的结果选择方法和分工。
- `activate --outcome <结果> [--criterion <条件>] [--architecture <模型选择>]` 建立目标。用户指定时传 `--user-architecture`。需要并发、接续或委派时加 `--persist`，后续保留 `--goal <返回的ID>`。短任务使用 `--goal -`，从标准输入传最近一次带 state 的响应。
- 将用户要求的分工与架构的主角色权限对照。独立复核用 `--require independent-review`，需要成员实施时使用 `--require delegation`。先对照宿主实际工具和授权，通过全局 `--available` 报告本轮可用特性并沿用该前缀。检查激活结果中的 `required_features` 和主角色说明。`--criterion` 记录文字条件。原生工具返回的实际会话标识才能用于绑定。
- 用 `discover <应用:模块>` 比较候选。按 `context` 返回的 `interfaces` 或 `describe <能力ID>` 取得 `contracts`、参数、约束和验收条件。有 `request_schema` 时按其示例填入真实版本引用、输出和参数，通过 `invoke <能力ID> --request '<JSON>'` 执行。成功后用 `operation.outputs` 的引用衔接下一项能力。
- 预设任务用 `tasks` 和 `context <任务ID>`。`reference_only` 表示仅有参考资料。仅需补充领域材料时才 `read <能力ID> <材料名>`，编辑模板用 `export <模块或任务ID> <资源名> --to <新文件>` 取副本。缺少必要契约时记录缺口，禁止改走应用目录。
- 按需组合能力，使用[产物与验收](references/results.md)记录来源、核对实际成果。目标输出写到专用工作区，按版本引用最终文件。交付前再将成品复制到约定位置。
- 需要且允许委派时先读[会话与共享工作](references/sessions.md)，按主角色约定尽早分配可独立实施的工作。`via_roles` 指明可委派角色，传入所需的每个 `--capability` 和成员自己的 `--output-dir`。交付形成后再独立复核。原生会话和 Goal 的实际状态以宿主回执为准。按完成条件逐项检查结果，说明未解决项与依据。
