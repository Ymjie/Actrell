# 成果与签收

[文档首页](../README.md) · [委派与接班](delegation.md) · [验收规则](../reference/runtime.md#验收与提交)

以下命令使用首页定义的 `W`。主会话在 `workspace` 中生成文件，成员在自己的 `output_dir` 内生成文件。使用宿主的文件工具回读、核对后再登记。

三个架构都登记文件来源、验收证据和签收记录。`solo` 与 `shared-work` 的主会话可以发布文件。`delegated-work` 由实施成员发布，主会话核对并采纳。未指定 `--criterion` 时，当前阶段以工作目标作为验收条件。[架构分工](../reference/architecture.md)

## 版本和来源

```sh
W add-input orders inputs/orders.csv --format csv/v1
W publish report report.csv --format csv/v1 --source orders@1
W artifacts --ref report@1 --detail
```

- `add-input` 的相对路径从命令执行目录解析。原件改动后再次同名登记，生成新版。
- `publish` 的路径相对当前输出根。每个实际来源传一次 `--source`。多份候选材料中只选参与生成结果的版本。
- 名称由英文字母、数字及连接用的短横线或下划线组成。`--expect` 预留必交成果名称和大小写，原件另取名字。
- 同名改版使用新路径。换人改版时在委派中用 `--supersede report@1` 授予替换权，要读取旧版还需 `--input report@1`。先结束上一份委派。跨阶段处理旧成果时显式移交该版本。

`artifacts` 返回归属、来源、采纳与失效状态。加 `--detail` 可查看路径和文件摘要。`status` 的 `version_issues` 列出异常，验收沿实际选中的依据递归检查来源。

## 验收依据

```sh
W evidence '重复编号已去重' --basis '回读后逐项核对原件' --ref report@1
W status --brief --deliver report@1
```

使用 `W context` 返回的 `acceptance` 中的条件原文。每条证据有独立的 `evidence_id`。架构选择验收依据，公共验收函数逐项核对条件和必交成果。[验收实现](../../lib/acceptance.py)

`--receipt 委派ID` 关联已采纳的交接。只给回执时，证据覆盖该次交接采纳的全部版本。若多个成果独立，逐条用 `--ref` 限定依据，便于某个来源失效后继续采用其余有效版本。用 `decide '理由'` 保存取舍记录。

### 原子批量登记

`add-input`、`publish` 和 `evidence` 都接受 `--batch - --request-id 本批唯一ID`。每次标准输入一组同类 JSON 记录，任一条失败会放弃整批修改。报错下标从 0 开始。下例假设两个文件都已生成并核实。

```sh
W publish --batch - --request-id reports-1 <<'JSON'
[
  {"name":"table","path":"table.csv","format":"csv/v1","sources":["orders@1"]},
  {"name":"summary","path":"summary.txt","format":"text","sources":["table@1"]}
]
JSON
```

原件行使用 `name`、`path`、`format`。证据行使用 `basis` 和适用的 `criterion`、`refs`、`receipt`。重试时使用原请求 ID 和原始内容，已登记文件须保持一致。

## 预检和签收

激活时的 `--criterion`、`--expect` 和 `--delivery-dir` 分别约定验收条件、必交名称和签收位置。先用 `W finish --check --deliver report@1` 查看 `gaps`，多份成果重复传 `--deliver`。

| 交付方式 | 操作 |
| --- | --- |
| 只登记版本 | 预检通过后执行 `W finish --deliver report@1`。 |
| 一次签收 | 约定交付目录后，`content_ready=true` 且只缺签收回执时，执行下列命令。 |
| 分批签收 | 每批使用不同的 `--request-id` 和 `--batch-dir` 子目录。终验时逐个传 `--delivery`。 |

```sh
W deliver --request-id release-1 --ref report@1=details/report.csv
W finish --delivery release-1
```

`--ref 版本=相对路径` 指定文件布局，省略等号和路径时沿用文件名。Trellis 原样复制并复核内容。签收中断时执行 `W resume` 或重试原请求。

## 交付后复查

- `W status --brief` 查看签收 ID、目录、逐版本清单和 `delivery_issues`。多批次按签收 ID 列在 `delivery_batches`。
- `W status --detail` 或 `W resume` 返回 `completion`，可追溯实际使用的 `acceptance_evidence`、`acceptance_versions`、`acceptance_receipts` 和 `delivery_ids`。
- 终验时传入 `--request-id`，后续可用原请求 ID 和相同参数取回关单回执。
