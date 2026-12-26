# 运行命令

RUN 是安装目录里的 run。以业务目录为当前目录，或在子命令前加 --project 业务目录。可用 UTF-8 的 JSON 对象参数，或用 - 代替一份 JSON 从标准输入读取。

~~~sh
RUN start
RUN start quorum-vote
RUN start quorum-vote '{"topic":"选址","choices":["东","西"],"voters":["甲"],"quorum":1}'
RUN act ID vote '{"voter":"甲","choice":"东"}'
RUN read ID
RUN act ID finish '{"tally":{"东":1,"西":0}}' --check
RUN act ID finish '{"tally":{"东":1,"西":0}}'
~~~

1. start NAME 发现，传入输入对象才创建。空输入写 {}。--definition、--version、--definition-id、--trial、--model 和 --check 见[编译](compilation.md)。
2. read 无参数查实例，带 ID 查看当前状态。--ref 查局部，--since REV 查变化，可用 --offset N --limit N 翻页。
3. act ID 操作名 '参数对象'，支持 --request-id KEY、--expected-revision REV 和 --check。参数与当前 actions 中的模板同形。出现 more 时用 --ref action/操作名 查完整字段。操作没有参数时传 {}。

成功时标准输出为 JSON。参数或业务拒绝时从标准错误读取 JSON。参见[恢复](recovery.md)。
