# 会话与共享工作

`discover` 的 `supported` 列出适配器支持，`unconfirmed` 列出当前会话尚未报告的特性。确认实际工具与授权后，带独立复核的目标可以使用以下示例。后续命令沿用相同的全局参数和 `--goal <ID>`。

```sh
bin/trellis --host codex --available offline,local-files,delegation,control activate --persist --require independent-review --outcome '独立复核交付清单'
```

`context` 返回当前角色允许的动作。成员从 `interfaces` 按完整能力 ID 取得已委派的契约，用 `inputs` 的版本引用和 `output_dir` 内的相对路径填写[调用请求](results.md)。标为 `execution=proposal` 的结果只代表调用建议。由 Codex 根据当前工具名和权限执行相应动作，核对真实返回。Trellis 接收调用方报告的会话和发送者标识，核对它们与委派记录的一致性。

1. 用 `delegate member --responsibility <职责> --question <问题>`，独立复核用 `reviewer`。重复传入 `--input <引用>`、`--capability <能力ID>`、`--constraint <约束>`、`--exclude-session <实际会话>`。按需限定 `--task <任务ID>` 或 `--output-dir <专用目录>`。默认为只读。用返回的 call 发起原生会话，保留 assignment.assignment_id。
2. 成功创建后立即 `bind --assignment <委派ID> --session-id <真实会话>`。绑定前子会话拿不到上下文。若子会话先返回，用 followup 通知它继续。结果不明时先核对宿主，保留待核实状态。
3. `session <动作> --assignment <委派ID>` 准备后续调用。`message --message <内容>` 补充信息，`followup --message <内容>` 唤起会话，`interrupt` 中断，`list` 查会话，`wait [--timeout-ms <毫秒>]` 等待任一通知。核对发送者和实际回复。超时后继续核实。恢复时可将宿主清单逐条传给 `resume --live-session <真实会话>`，确认宿主清单为空时使用 `resume --no-live-sessions`。
4. 收到回复后用 `handoff --assignment <委派ID> --session-id <实际发送者> --summary <结论和依据> --verdict accepted|partial|blocked [--artifact <相对路径>]`。主会话判断是否采纳。旧输入和迟到回执以当前状态为准。已确认启动失败或终止后用 `withdraw --assignment <委派ID> [--session-id <真实会话>] --reason <核实依据>`。

共享实施架构可用 `work list [--since <游标>]`、`work offer <问题>`、`work claim <事项ID>`、`work done|release <事项ID> <结果或理由>`。用 `work message <委派ID或main> <消息>` 留言，`work challenge <异议>` 提交异议，主角色 `work resolve <事项ID> <裁决和依据>`。用 `coord facts list --json` 和 `coord questions` 查目标共享记录。独立复核者按只读委派直接答复。

原生目标按宿主规则按需使用。用 `native get` 或 `native create` 生成调用，实际成功后 `native bind --id <真实标识>`。完成本地验收并复查同一宿主目标后才可用 `native complete --id <真实标识>` 准备同步。
