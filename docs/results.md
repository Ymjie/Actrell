# 版本与交付

以下子命令都沿用当前会话的工作项命令前缀。主会话使用适配器脚本，成员使用带委派与接单密钥的核心命令。需要限定首次提交的修订时，在子命令前加 `--revision N`。

- `add-input a inputs/a.csv --format csv/v1` 登记原件。`--expect` 预留成品名称及大小写，原件使用单独名称。路径相对命令执行位置。原件更新后同名登记新版。
- 用宿主工具在 `workspace` 或当前 `output_dir` 生成文件并回读。`publish rank_data ranks.csv --format csv/v1 --source a@1` 中的文件路径相对该输出根，`--source` 可重复。名称由英文字母和数字组成，可用下划线或短横连接。新版使用同名和新文件。`artifacts --ref rank_data@1` 点查归属、来源和有效性，加 `--detail` 查看路径、摘要及登记记录。
- `evidence '验收条件原文' --basis '实际查验方法和结论' --ref rank_data@1` 记录依据。可多次 `--ref`，可用 `--receipt 已采纳委派ID` 关联答复。只指定回执时，证据覆盖该回执中明确采纳的全部版本。同一回执有多个独立分支时，用 `--ref` 限定本次核对的版本。用 `decide '理由'` 保存取舍。每条新证据有独立的 `evidence_id`，同批多条共享提交修订。没有生效条件时可省略条件原文，用 `evidence --basis 核验依据 --ref 版本` 绑定文件。
- 三类登记均支持 `--batch - --request-id 本批唯一ID`。标准输入给同类 JSON 数组，按顺序处理，每批原子提交。示例分别为 `[{"name":"a","path":"inputs/a.csv","format":"csv/v1"}]`、`[{"name":"rank_data","path":"ranks.csv","format":"csv/v1","sources":["a@1"]}]`、`[{"criterion":"验收条件原文","basis":"核对依据","refs":["rank_data@1"]}]`。重试发布时，同一文件的绝对路径和输出根下的相对路径都能取回原回执。条目下标从 0 开始。
- `--criterion`、`--expect` 和 `--delivery-dir` 分别约定验收条件、必交名称和交付方式。阶段默认条件由声明中的 `default_criterion` 决定。登记的中间成果可单独作为依据。`status` 中的 `version_issues` 列出版本异常，验收沿实际引用核实来源。
- `status --brief --deliver rank_data@1` 或 `finish --check --deliver rank_data@1` 检查缺口，`--deliver` 可重复。按 `gaps` 补齐证据和架构要求。只需登记时使用 `finish --deliver rank_data@1` 完成。
- 若激活时约定了 `--delivery-dir delivery`，由有权实施的会话先在工作区验证内容和相对链接。`content_ready=true` 且只缺签收时，执行 `deliver --request-id release-1 --ref rank_data@1=details/ranks.csv`。逐个传 `--ref 版本[=相对路径]`，默认用文件名。签收成功后，`finish --delivery release-1` 回读并校验签收文件后关单。需要单独查看签收缺口时加 `--check`。中断后用 `resume` 对账或原请求重试。
- 只读接班时，先用 `status --brief` 查看已完成工作项的签收 ID、目录和逐版本清单。多个签收批次的目录和文件按签收 ID 列在 `delivery_batches` 中。`delivery_issues` 列出落盘文件和来源的当前差异。要追查某个版本的生成路径、来源和登记记录，再用 `artifacts --detail --ref 版本`。需要终验前的预检时，才向 `status` 传入 `--deliver` 或 `--delivery`。
- 用 `deliver --batch-dir first --request-id release-1 --ref first@1` 将一批已核验的文件签收至交付根下的子目录。各批次可在其他工作继续时签收。最终用 `finish --delivery release-1 --delivery release-2` 核验累计签收、每项验收条件及必交成果。重复正式关单时传原 `--request-id` 和相同参数，可取回原关单依据。`status --detail` 或 `resume` 的 `completion` 保存 `acceptance_evidence`、`acceptance_versions`、`acceptance_receipts` 和签收 ID。

[公共指南](README.md)
