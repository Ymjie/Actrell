# 运行命令

RUN 代表 python3 /安装目录/actrell/__main__.py，在 POSIX Shell 中也可以直接执行 /安装目录/actrell/run。在业务目录执行，或把 --project 目录放在子命令前。三个命令都接收一份完整的 UTF-8 JSON 参数对象，与[原生工具](tools.md)共用字段。

~~~sh
RUN start --json '{}'
RUN start --json - <<'JSON'
{"inputs":{"topic":"核对发票"}}
JSON
RUN read --json '{"instance_id":"ID"}'
RUN read --json '{"instance_id":"ID","ref":"action/finish"}'
RUN act --json '{"instance_id":"ID","view_id":"当前视图号","action":"finish","values":{"result":"已核实的结果"},"check":true}'
~~~

示例假设启动表单要求 topic、交付表单要求 result。将 ID 和视图号换成真实回执中的值，按当前表单填写。成功读标准输出，拒绝读标准错误的 JSON。详见[恢复](recovery.md)。

## 首次试跑与盲测

取得 definitions NAME --behavior ID 的 trial_start 后，把整个对象原样传给 start 取表单。再在同一对象加入 inputs，保留 name、definition_id、trial=true。这样即使项目尚未绑定架构，也能准确试跑指定候选。查看结果用 read，继续试跑用 act。反推者根据实际行为写出自己的理解，再由核对者查阅原文。[试跑与选版](compilation.md)

## 宿主管理

管理命令直接传参数。例如用 `RUN config` 查当前项目绑定，用 `RUN architectures` 列出架构。架构名取回执中的 qualified_name，如 user/editor，斜杠后是架构目录名。

- 项目 .actrell/config.json 可写 {"architecture":"user/名称"}。省略时自动绑定唯一随包项。`RUN start --json '{"name":"库名/名称"}'` 获取原文和启动表单。编译及选版见[编译手册](compilation.md)。
- RUN instances 和 RUN trials 提供含版本与来源的清单。外部代码的授权见[作者指南](authoring.md)。
