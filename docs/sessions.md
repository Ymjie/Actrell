# 委派与接续

主会话沿用当前宿主的适配器入口。成员保留委派消息里的完整核心命令前缀，其中包含工作项 ID、委派 ID 和接单密钥，先执行 `context --wait-bound 15`。待绑定时重试。按返回的职责、动作、受托输入和输出目录工作。`output_dir` 为空值表示只读。有输出目录且尚未创建时，先建立该目录再写文件。`context --brief` 查看更新。创建和控制会话受当前架构、用户授权及宿主可用工具约束。

需要追踪多次派工时传 `--task-key`。每次派工使用新的 `--request-id`，重试相同请求可取回原 `assignment_id` 与 `member_entry`。先核查真实会话再决定是否启动。`--output` 可重复指定约定的名称、相对文件名和格式。示例使用外部测试架构 `flow`。

```sh
delegate member --question '有哪些重复编号' --responsibility '逐项核对' \
  --task-key duplicates --request-id attempt-1 --input orders@1 --output-dir checks \
  --output '{"name":"duplicates","path":"duplicates.txt","format":"text"}'
```

成员将 `publish_commands` 给出的参数接到自己的命令前缀后。单一来源已填入，多个可选来源按 `source_choices` 补齐实际使用的 `--source`。输入失效时联系直接上级更新授权，再取 `context`。

1. `delegate 角色 --question '具体问题' --responsibility '职责' --input a@1 --output-dir 子目录` 准备一次委派。角色从 `roles` 选取，按 `guidance.role_constraints` 核对初始材料和写权限。输入和 `--constraint`、`--exclude-session` 可重复。省略输出目录为只读。换人更新成果时用 `--supersede book@1` 授予当前版本的同名改版权，读取另用 `--input`。上一次委派须已关闭。主会话也可将自己的当前阶段成果交给成员改版，跨阶段时先用 `transition --carry book@1` 移交该版本。
2. 主会话按适配器返回的 `call` 通过宿主工具启动。成员获准再委派时，用核心返回的 `member_entry` 作为新成员的完整前缀，通过本会话的原生工具创建隔离会话，要求新成员先执行 `context --wait-bound 15`。每取得一个真实会话标识，下一次调用就执行对应的 `bind --assignment 委派ID --session-id 实际标识`，再启动其他成员或继续业务计算。宿主还明确给出线程 ID 时可加 `--thread-id`。`team` 查看绑定、父子关系和回执状态。
3. `session 动作 --assignment 委派ID` 取得控制建议。主会话读取适配器的 `call`，成员从核心返回的 `operation` 取得会话标识和动作，再使用本会话的宿主工具。已取得原生会话标识时可直接使用获准的宿主工具等待。等待可由任一会话的事件唤醒，收到回复后核实发送者与实际结果。
4. 直接上级在核对实际回复后执行 `handoff --assignment 委派ID --session-id 实际发送者 --verdict accepted --summary '核对依据' --ref book@1`。逐个列出采纳的有效版本。部分输入改版时，仍可采纳来源有效的独立成果。纯判断以具体结论和依据交接。部分完成用 `partial`，受阻用 `blocked`。切换阶段后，使用同一发送者和载荷可重取原交接回执。确认终止后可 `withdraw --assignment 委派ID --session-id 实际标识 --reason '核实依据'`。先收回下级再关闭上级。
5. `coord 动作名` 按当前架构的 `extensions` 声明使用。写入可传 `--request-id`，预检可传 `--check`。阶段切换先 `transition --name 新阶段 --architecture 新架构 --carry book@1 --reason '理由' --check`。预检通过后在子命令前加 `--revision 修订号`，将 `--check` 换成 `--request-id 唯一请求ID`。`--carry` 可重复。`--require` 的硬条件延续到后续所有阶段，`--stage-require` 只约束新阶段。切换后重新取 `context`。可用 `status --stage s1 --detail`、`team --stage s1` 回查历史。架构支持时可在 `coord` 后加 `--stage s1` 只读回查。
6. 新主会话按宿主实际清单 `resume --live-session 实际标识`，可重复提供。已确认清单为空用 `--no-live-sessions`。核对未确认会话和交付记录。需要外部条件时 `block '原因和恢复条件'`。取消时先 `cancel '理由'`，核对在途事项并回收后再次取消。

架构允许结束可选工作时，`finish --check` 和 `transition --check` 会列出 `close_assignments`。正式提交会关闭这些委派，成员可用原接单前缀读到原因。仍需核对宿主时，`resume` 和 `status` 会显示 `pending_host_cleanup`。用宿主实际工具检查或中断；确认会话已结束后，用 `withdraw --assignment ID --session-id 实际标识 --reason '核实依据'` 记录处置。

[公共指南](README.md)
