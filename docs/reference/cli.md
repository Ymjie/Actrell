# CLI 调用示例

[文档首页](../README.md#快速开始) · [内置架构](architecture.md) · [运行时接口](runtime.md)

沿用首页的 `T` 和 `W`。激活后设置 `WORK_ID`，涉及文件时再设置 `WORKSPACE`。用 `W help` 查询接口用途分组，用 `W help 动作` 查看架构说明、当前参数、可用目标和示例。CLI 参数解析器由同一份架构契约生成。JSON 和多行文本参数可用 `-` 从标准输入读取。

## 投票

```sh
T activate --architecture vote --outcome '是否发布' --choice yes --choice no --quorum 2
# 从激活结果设置 WORK_ID 后执行
W help 投票
W help cast
W cast --voter alice --choice yes --request-id alice-1
W cast --voter bob --choice no
W tally
W close '已收齐两票'
```

## 委派与接单

以下例子使用 `delegated-work`，假设项目已有 `inputs/orders.csv`。只读任务省略输出目录和文件声明，多文件任务重复传入 `--output`。

```sh
T activate --architecture delegated-work --outcome '找出重复订单' --expect duplicates
```

```sh
W add-input orders inputs/orders.csv --format csv/v1
W delegate member --question '哪些订单号重复出现？每个编号只列一次。' \
  --responsibility '核对订单' --input orders@1 --task-key duplicates \
  --output-dir checks --request-id attempt-1 \
  --output '{"name":"duplicates","path":"duplicates.csv","format":"csv/v1"}'
```

保存 `assignment.assignment_id` 为 `ASSIGNMENT`。按授权执行宿主的 `call`，用 `W team` 核对结果。手动绑定时，将真实会话 ID 记为 `SESSION`，执行 `W bind --assignment "$ASSIGNMENT" --session-id "$SESSION"`，有实际线程标识时加 `--thread-id`。`W session 动作 --assignment "$ASSIGNMENT"` 返回宿主控制建议。

创建结果未知时先查宿主记录。原请求 ID 和参数可取回原委派与成员入口。重新派工沿用 `--task-key`，改用新的请求 ID 和独立输出目录。

成员已有完整任务时直接执行。只有专用前缀时追加 `context --wait-bound 15`，等待绑定时按 `retry` 重试。写入 `output_dir` 后回读核实，将 `publish_commands[0]` 接到原前缀后执行。多文件任务把 `publication.rows` 数组传给标准输入。出现 `source_choices` 时，单文件追加实际使用的 `--source`，多文件逐行补齐 `sources`。[接单字段与增量更新](runtime.md#接单信息)

## 收件与交接

先用 `W team --detail` 查找自动登记的原话。需手动收件时，核实实际发送者和轮次 `TURN` 后执行下例。用 `--message -` 可从标准输入读取原文。

```sh
W receive --assignment "$ASSIGNMENT" --session-id "$SESSION" \
  --turn-id "$TURN" --message '重复订单号为 41，已发布 duplicates@1。'
W artifacts --detail --ref duplicates@1
```

核对文件和来源，从 `team --detail` 或 `receive` 选择对应的 `reply_id` 作为 `REPLY_ID`。每个采纳的版本各传一次 `--ref`。

```sh
W handoff --assignment "$ASSIGNMENT" --session-id "$SESSION" \
  --reply-id "$REPLY_ID" --verdict accepted --summary '已核对编号与行数' --ref duplicates@1 --basis '复查原件仅 41 重复'
W finish --deliver duplicates@1
```

多个验收条件时，随 `--basis` 提供 `--criterion 条件原文`。也可单独用 `evidence` 登记依据。

同时具备收件和交接权限时，可用 `--message 原话 --turn-id 轮次` 代替 `--reply-id`。尚未收件时也可只登记上级的 `--summary`。`accepted`、`partial`、`blocked` 都会结束本次委派，需要追问时先联系原会话。

## 独立复核

两个团队架构都支持激活时加 `--require independent-review`。使用 `reviewer` 只读身份。以下命令追加到复核者的专用前缀，核对通过时填 `pass`，未通过或尚不确定时分别填 `fail`、`uncertain`。

- 核对文件用 `review --ref duplicates@1 --verdict pass --basis '复算一致'`，可重复传入 `--ref`。
- 核对文字结论用 `review --criterion '条件原文' --evidence-id 证据ID --verdict pass --basis '复查依据'`。
- 开启 `--require original-first` 时，先执行 `baseline --basis '核算方法及初判'`。主会话核对初判后用 `W grant-input --assignment 委派ID --input duplicates@1` 追加授权。

主会话用 `W receipts --brief` 查阅结论与有效性，再决定如何交接。

## 工作板与事实

`shared-work` 的工作板和事实命令返回值位于 `result`。[共享实施规则](../../architectures/shared_work/protocol.md)

| 操作 | 命令 |
| --- | --- |
| 读取、增量 | `W board`，随后用 `W board --since 游标` |
| 提议与认领 | `W offer --text '核对行数'`，随后 `W claim --item 事项ID` |
| 完成或交还 | `W done --item 事项ID --text '核对依据'`，交还时改用 `release` |
| 公开或定向消息 | `W note --text '发现'` 或 `W message --to 收件ID --text '待确认'` |
| 异议与裁决 | `W challenge --text '疑点'`，主会话用 `W resolve --item 事项ID --text '裁决依据'` |

```sh
W add-fact --data '{"id":"row-2","title":"订单 41 重复","status":"open","tags":["订单"]}'
W questions
W update-fact --data '{"id":"row-2","status":"resolved","evidence":["原件第 2 行和第 5 行"]}'
W facts --id row-2 --history
```

新增和更正可通过 `--data -` 输入 JSON 数组，整批提交。`facts` 支持 `--query`、`--source-agent`、`--status`、`--type`、`--tag` 和 `--limit`。

## 文件版本与签收

以下 `solo` 示例假设已有 `inputs/list.csv`，目标目录 `delivery` 尚未创建。

```sh
T activate --architecture solo --outcome '交付清单副本' \
  --criterion '副本与原件逐字节一致' --expect list --delivery-dir delivery
```

设置 `WORK_ID` 和 `WORKSPACE` 后登记原件，回读核对副本。原件相对路径从命令执行目录解析，发布路径从当前输出根解析。

```sh
W add-input source inputs/list.csv --format csv/v1
cp inputs/list.csv "$WORKSPACE/list.csv"
cmp inputs/list.csv "$WORKSPACE/list.csv"
```

确认 `cmp` 成功后，登记实际来源和依据。`evidence` 使用条件原文，未指定条件时使用工作目标。

```sh
W publish list list.csv --format csv/v1 --source source@1
W evidence '副本与原件逐字节一致' --basis 'cmp 核对一致' --ref list@1
W status --brief --deliver list@1
```

当 `content_ready=true` 且只缺签收回执时，执行以下命令。多份成果重复传入 `--ref`，自定义布局可写作 `--ref list@1=details/list.csv`。

```sh
W deliver --request-id release-1 --ref list@1
W finish --delivery release-1
```

- 分批签收时每批使用独立的 `--request-id` 和 `--batch-dir`，最终逐个传 `--delivery`。签收中断时执行 `W resume` 或重试原请求。
- 只登记版本时，创建工作项时省略 `--delivery-dir`，用 `W finish --check --deliver list@1` 预检，确认后去掉 `--check`。纯文字任务可在登记依据后直接 `W finish`。
- 原件改动后同名重新登记。成品同名改版使用新路径。换人改版先结束上次委派，使用 `--supersede list@1` 授予替换权，读取旧版另加 `--input list@1`。
- `W status --detail` 的 `completion` 记录使用的证据、版本和回执。`W status --brief` 可核对签收清单和 `delivery_issues`。

## 批量登记

`add-input`、`publish`、`evidence` 使用 `--batch - --request-id 本批唯一ID` 接收同类记录。任一条失败则整批撤销，报错下标从 0 开始。此例假设已核实两个文件。

```sh
W publish --batch - --request-id reports-1 <<'JSON'
[
  {"name":"table","path":"table.csv","format":"csv/v1","sources":["source@1"]},
  {"name":"summary","path":"summary.txt","format":"text","sources":["table@1"]}
]
JSON
```

原件行填 `name`、`path`、`format`。证据行必填 `criterion` 和 `basis`，可附 `refs`。团队架构还可附 `receipt` 关联成员交接。重试时使用原请求 ID 和内容。

## 接班与恢复

用 `W context` 查当前职责。`solo` 和团队架构用 `W status` 查看进度，`W resume` 恢复中断的签收。团队工作项用 `W team --detail` 核对回复、缺少的成果和实际会话。只有团队架构的 `W resume` 接受会话参数，可重复传入 `--live-session 实际会话ID`，确认没有存活会话时传 `--no-live-sessions`。

核实会话已终止后，用 `W withdraw --assignment "$ASSIGNMENT" --session-id "$SESSION" --reason '已确认停止'` 撤回。先处理下级，再处理上级。尚未启动时可省略会话 ID。`block '原因'` 暂停工作项，`resume` 接续。`cancel '原因'` 发起取消，回收完在途任务后再次取消。

需要更换协作方式时，宿主 Agent 为下一项任务重新执行 `T activate`。用新工作项的 `add-input` 登记上一个任务的成果文件，文字结论由宿主随新任务提供。

退出码 `0` 表示成功，`1` 表示写操作有缺口或绑定等待超时，`2` 表示参数、权限、版本或状态冲突。
