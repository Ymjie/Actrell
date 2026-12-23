# 版本化成果与验收

命令沿用当前目标的宿主前缀。先取 `context` 或 `resume` 确认当前输出目录、版本与职责。`status` 查看进度，`artifacts` 查看主会话的产物索引。需要防止过期写入时加全局 `--revision <当前修订>`。

- `add-input a <原件路径> --format <格式/版本>` 返回 `a@1`。原件变化后用原名登记下一版。`describe <能力ID>` 取得约束、输入输出端口、限制和材料名。
- `contracts` 提供当前端口的格式说明与例子。`formats` 是补充材料别名。需要查看模板时，通过 `export` 取得副本后操作。生成新版交付物时使用新路径和相同的逻辑名称，先检查 `artifacts` 返回的引用与来源。`audit` 只统计当前目标中仍有效的成功调用。
- `request_schema.examples[0]` 给出完整请求。将示例输入换成本次版本引用，核对必填参数和输出路径。文稿示例为 `invoke publishing:articles:count-lines --operation count --request '{"input":{"document":"a@1"},"output":{"result":"lines.json"}}'`。参数写在请求的 `parameters` 中。检查 `operation.status`，成功后从 `operation.outputs.<端口>.ref` 取得下一步的输入引用。
- `invoke <能力ID> --operation <操作名> --input <端口>=a@1 --output <端口>=<新文件> [--param 名称=值]`。按 `describe` 返回的 `parameters` 填写参数。每个端口单独传参。输出引用默认使用端口名，也可用 `端口=名称=新文件`。相对输出路径由主会话工作区或成员输出目录解析，只填该目录内的相对路径。失败或超时后先核对日志和已有产物，同一操作名重试会复用记录。旧任务工具可用 `list <任务ID>` 及 `run <任务ID> --run-dir <工作区内新目录> <工具> -- <参数>`。
- 宿主临时处理授权材料后，用 `publish <名称> <工作区内文件> --format <格式/版本> --source a@1` 记录来源。用 `decide <决定和理由>` 记录取舍。需要外部条件时 `block <缺口和恢复条件>`。`resume` 会核实操作记录，按宿主当前会话核对仍在途的工作。
- 逐项检查实际内容。用 `evidence <条件原文> --basis <核对依据> [--ref <版本引用>] [--receipt <委派ID>]` 记录。`finish --check [--deliver <引用>]` 查看缺口。完成后以相同交付引用运行 `finish`。独立复核时核对真实答复和版本。仅复制模板无法证明已完成交付。
