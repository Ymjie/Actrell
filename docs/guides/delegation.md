# 委派与接班

[文档首页](../README.md) · [成果与签收](delivery.md) · [宿主接口](../reference/runtime.md)

主会话用首页的 `T` 创建工作项并设置 `WORK_ID`，随后用 `W` 操作它。下面以内置委派架构 `delegated-work` 为例。`member` 可以发布文件，主会话负责委派和采纳。

## 主会话发出任务

```sh
T activate --architecture delegated-work --outcome '找出重复订单' --expect duplicates
```

取得工作项 ID 后，登记原件并说明交付要求。只读判断可以省略 `--output-dir` 和 `--output`。多文件任务重复传入 `--output`。

```sh
W add-input orders inputs/orders.csv --format csv/v1
W delegate member --question '哪些订单号重复出现？每个编号只列一次。' \
  --responsibility '核对订单' --input orders@1 --task-key duplicates \
  --output-dir checks --request-id attempt-1 \
  --output '{"name":"duplicates","path":"duplicates.csv","format":"csv/v1"}'
```

1. 保存返回的 `assignment.assignment_id` 为 `ASSIGNMENT`。宿主用 `call` 建议启动真实会话，把 `member_entry` 作为专用命令前缀交给成员。
2. 收到真实会话 ID 后，将它记为 `SESSION`，立即执行 `W bind --assignment "$ASSIGNMENT" --session-id "$SESSION"`。有明确线程 ID 时可加 `--thread-id`。
3. 用 `W team` 查看绑定和在途任务。需要控制会话时，用 `W session 动作 --assignment "$ASSIGNMENT"` 取得操作建议，再由宿主执行。

`task_key` 关联同一逻辑任务的多次尝试。重试原请求要带相同的 `--request-id` 和参数，可取回原委派和成员入口。重新派工使用新的请求 ID 和独立输出目录。创建结果未知时，先核对宿主记录。

## 成员接单

已收到完整任务说明时，按说明处理。只收到专用命令时，在完整前缀后追加 `context --wait-bound 15`，返回 `pending=bind` 时稍后重试。绑定后读取 `question`、`inputs`、`instructions` 和 `guidance`。

| 任务 | 成员操作 |
| --- | --- |
| 只读判断 | 按 `inputs` 的版本与路径核对材料，直接回复结论和依据。 |
| 单文件 | 在 `output_dir` 内按 `publication.rows` 的相对路径写入，按需建目录。回读确认后，把 `publish_commands[0]` 接到专用前缀后执行。 |
| 多文件 | 回读全部文件后，用同一条批量命令提交，将 `publication.rows` 的 JSON 数组送入标准输入。 |
| 多个来源 | 从 `source_choices` 选择实际使用的版本。单文件追加一个或多个 `--source`，多文件逐行填写 `sources`。 |

发布完成后，回复核对结果及返回的 `artifact.ref` 或 `results[].ref`。已登记路径保留给原版本。改版时查看当前 `publication.rows` 指定的新路径。

### 材料和步骤变化

`context --brief` 返回当前简版任务。把上次完整或简版接单 JSON 送入 `context --brief --since -` 的标准输入，取得本次变化。`changes` 给出要整体替换的字段，`removed` 列出要删除的字段。将这些变化和新的修订号合入原任务后，可继续作为下一次比较的基准。

- `stale_inputs` 列出失效版本。联系直接上级更新授权，再按新材料核算。
- `guidance.wait` 说明等待条件。获得新授权后，检查 `inputs`、`guidance.steps` 和 `actions`。
- `stop=true` 表示委派已结束。按 `reason` 停止工作。

具备 `delegate` 权限且名额允许时，成员可使用自己的命令前缀继续委派。成员负责绑定和核对自己直接下级的成果。取得 `use-child-outputs` 权限后，可将已采纳且有效的下级版本作为来源。

## 直接上级收件与采纳

成员的原话、文件和采纳决定分别保存。文件可先到，回复也可先到。上级在宿主核实实际发送者和本轮标识 `TURN` 后登记原文，`--message -` 接收标准输入。

```sh
W receive --assignment "$ASSIGNMENT" --session-id "$SESSION" \
  --turn-id "$TURN" --message '重复订单号为 41，共 1 行，已发布 duplicates@1。'
W team --detail
W artifacts --detail --ref duplicates@1
```

`receive` 返回 `reply.reply_id`。同一委派、会话和轮次的相同原文只记录一次，内容冲突会报错。追问后用新的轮次标识。核对版本、来源和实际文件，选定原始回复 ID 为 `REPLY_ID` 后再采纳。

```sh
W handoff --assignment "$ASSIGNMENT" --session-id "$SESSION" \
  --reply-id "$REPLY_ID" --verdict accepted --summary '已核对编号与行数' --ref duplicates@1
W evidence '找出重复订单' --receipt "$ASSIGNMENT" --basis '复查原件，仅 41 重复出现'
W finish --deliver duplicates@1
```

- 上级同时具备 `receive` 和 `handoff` 权限时，可将 `--reply-id` 换成 `--message 原话 --turn-id 本轮标识`，一次完成收件和交接。仅有上级核对摘要且尚未收件时，可直接以 `--summary` 交接，回执只保存上级判断。
- 纯文字判断关联收件当时的输入。文件采纳逐个列出实际选中的 `--ref`，可只选有效的部分。`partial` 和 `blocked` 用于登记未采纳的交接结果。三种交接都会结束本次委派，继续追问应在交接前进行。
- `--reply-id` 选择一轮原话，`evidence --receipt` 引用已采纳的委派 ID。已结束委派的迟到消息供接班追溯，标记为 `late=true`。

## 独立复核

在 `delegated-work` 中至少采纳一位实施成员的交接，交付文件须来自本阶段已采纳的实施成员。需要独立复核时在激活或切换阶段时加 `--require independent-review`。复核者使用 `reviewer` 只读角色，复核文件时排除作者和上游编制会话。

- 文件复核用 `coord review --ref duplicates@1 --verdict pass --basis '复算一致'`。可重复 `--ref`。复核未通过或尚不确定时分别填 `fail`、`uncertain`。改版后仅重核受影响的版本。
- 先独立判断再看成品时加 `--require original-first`。先给复核者原件。成员执行 `coord baseline --basis '核算方法及初判'` 后，上级用 `coord grant-input --assignment 委派ID --input duplicates@1` 授予成品，成员再核验。
- 纯文字判断交给新会话。向复核者提供验收条件、最新依据和 `evidence_id`。用 `coord review --criterion '条件原文' --evidence-id 证据ID --verdict pass --basis '复查依据'` 登记。批量证据以登记顺序区分同一条件的最新一条。

主会话用 `coord receipts --brief` 检查进度，核对后采纳复核者的交接。已采纳的否定结论会阻止对应版本通过。查看历史阶段可用 `coord --stage s1 receipts`。

## 工作板与共享事实

`shared-work` 允许主会话直接实施。项目可通过 `settings.shared-work.max_members` 限制在途成员数，设置 `member_delegation` 为 `true` 开放再委派。需要成员实际参与时加 `--require delegation`。只在本阶段使用工作板时可加 `--stage-require workspace`。

| 操作 | 命令 |
| --- | --- |
| 读工作板 | `W coord board`，增量读取时传 `--since 游标` |
| 提议与认领 | `W coord offer --text '核对行数'`，随后 `W coord claim --item 事项ID` |
| 完成或交还 | `W coord done --item 事项ID --text '核对依据'`，交还时改用 `release` |
| 公开或定向消息 | `W coord note --text '发现'` 或 `W coord message --to 收件ID --text '待确认'` |
| 提交和处理异议 | `W coord challenge --text '疑点'`，主会话用 `W coord resolve --item 事项ID --text '裁决依据'` |

未完成认领与待裁决异议会阻止验收。成员交接或退出时自动释放认领。事实按修订追加，记录实际操作者。新增和更正都可通过 `--data -` 从标准输入读取 JSON 数组，整批原子提交。

```sh
W coord add-fact --data '{"id":"row-2","title":"订单 41 重复","status":"open","tags":["订单"]}'
W coord questions
W coord update-fact --data '{"id":"row-2","status":"resolved","evidence":["原件第 2 行和第 5 行"]}'
W coord facts --id row-2 --history
```

`coord facts` 支持按 `--query`、`--source-agent`、`--status`、`--type`、`--tag` 和 `--limit` 筛选。验收依据另用 `evidence` 登记。

## 主会话接班

先用 `W status` 查看 `assignment_progress`。用 `W team --detail` 核对原话与交接，或用 `W resume` 读取完整记录并恢复待签收操作。接班时可重复传 `--live-session 实际会话ID`，确认没有存活会话时传 `--no-live-sessions`。

| `progress` | 处理方式 |
| --- | --- |
| `awaiting-creation-receipt`、`awaiting-thread` | 分别核对原生调用结果或等待成员通过入口关联实际线程。 |
| `created` | 创建与线程已确认。Codex 可从项目根目录运行 `python3.12 -IBS trellis/hosts/codex/hooks.py recover --work "$WORK_ID"` 继续绑定。 |
| `prepared`、`running` | 核对待绑定或进行中的真实会话。 |
| `published` | 查看 `published_refs` 中已登记的版本，核对成员回复。 |
| `replied` | 已收件，检查 `missing_outputs` 并向成员追问。 |
| `awaiting-handoff` | 按 `reply_ids` 选择原话，复核结论和成果。 |
| `accepted`、`stale` | 按 `selected_reply_id` 追溯决定，检查当前 `accepted_refs` 和失效原因。 |
| `partial`、`blocked`、`withdrawn` | 核对交接或撤回原因，再决定是否重派。 |
| `pending-cleanup` | 在宿主确认会话停止，登记清理结果。 |

已核实会话终止时，用 `W withdraw --assignment "$ASSIGNMENT" --session-id "$SESSION" --reason '已确认停止'` 撤回或确认清理。先处理下级，再处理上级。未启动的委派核实后可省略会话 ID。`block '原因'` 暂停工作项，`resume` 接续。`cancel '原因'` 发起取消，回收完在途任务后再次取消。

## 切换阶段

`transition --check` 先检查当前阶段与目标架构。正式提交时带上预检返回的 `revision` 和新的请求 ID。`--carry` 可重复指定移交的成果版本。

```sh
W transition --architecture solo --name signoff --reason '进入签收' --carry duplicates@1 --check
W --revision "$REVISION" transition --architecture solo --name signoff \
  --reason '进入签收' --carry duplicates@1 --request-id switch-1
```

在工作项完成前执行切换。进入新阶段后用 `W context` 获取当前动作。`W status --stage s1 --detail` 和 `W team --stage s1 --detail` 可追溯历史阶段，原架构声明的只读扩展动作可用 `W coord --stage s1 动作名` 查询。
