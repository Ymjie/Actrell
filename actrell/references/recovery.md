# 接续与错误恢复

- 压缩后用 read ID，忘记编号用 read。指定 ref 查 original、inputs、definition、records、record/名称、events、action/操作名、架构专有引用或 guides 中列出的手册。since 填上次已知修订，返回变化和当前操作，完整委托及既有记录用普通 read 获取。offset 从 0 开始，limit 为 1 到 200，按 next_offset 翻页。
- 根据 code、field、message 和 template 修正。更新已有记录带上当前 version。expected_revision 冲突时重新读取相关事实，修订判断。
- 写入前可指定 request_id。响应丢失时以相同编号、操作和原参数重放。reused=true 对应原修订，read 取得现状。收到 observation_error 时本次操作已提交，重新读取即可。
- 若 read 返回 interrupted，按 actions 执行 act ID retry '{}'。运行时使用原请求编号和已校验参数恢复。持续报错时保留实例及数据，检查架构依赖。封存后只读。
- start 的 check 只校验，去掉 check 后正式启动才产生实例号。act 的 check 为预演，would_complete 表示预计结果。正式 finish 返回 completed=true 才完成。
