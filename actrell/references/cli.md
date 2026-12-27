# 运行命令

RUN 代表 python3 /安装目录/actrell/__main__.py，在 POSIX Shell 中也可以直接执行 /安装目录/actrell/run。在业务目录执行，或把 --project 目录放在子命令前。define、start、read、act 都接收一份完整的 UTF-8 JSON 参数对象，与[原生工具](tools.md)共用字段。

需要署名时，给 read 和 act 显式传本人 credential，提交带本人 view_id。参见[参与者与交接](participation.md)。

## 点名已做好的架构

架构是抽象的方法，实例是承载具体业务的一次运行。用户可以点名项目、个人库、随包或注册库中的架构。用唯一短名或完整名称查表单，传入这次的实参创建独立实例。既有委托按实例号接续。

~~~sh
RUN start --json '{"name":"票据核对"}'
RUN start --json '{"name":"project/票据核对","inputs":{"topic":"核对下周票据"}}'
RUN read --json '{"instance_id":"ID"}'
~~~

仅传 name 查询。完整名称优先于项目配置，短名跨库重名时返回 architecture.ambiguous 和 choices。RUN architectures 名称 可查看详情。

知道架构时可用 RUN read --json '{"name":"票据核对"}' 按方法筛选正式实例。已移走的项目架构用完整名称查询实例快照。

## 项目架构

只保存方法时用 define，传 name 和 definition，修订时另传当前 version。回执含定义编号、版本、必填项、启动表单及流程诊断。check=true 只检查，正式保存后直接用名称和实参办理。定义中的 inputs 写字段规格。

~~~sh
RUN define --json '{"name":"project/票据核对","definition":{"goal":"核对发票","inputs":{"topic":{"type":"string"}}}}'
RUN start --json '{"name":"票据核对","inputs":{"topic":"核对本周采购票据"}}'
~~~

用 start {} 看已有的项目架构摘要或项目绑定的启动表单。空项目按任务生成。例中 RUN 是安装入口。

~~~sh
RUN start --json '{}'
RUN start --json - <<'JSON'
{"name":"project/票据核对","definition":{"goal":"核对发票","inputs":{"topic":{"type":"string"}}},"inputs":{"topic":"核对本周采购票据"}}
JSON
RUN read --json '{"instance_id":"ID"}'
RUN read --json '{"instance_id":"ID","ref":"action/finish"}'
RUN act --json '{"instance_id":"ID","view_id":"当前视图号","action":"finish","values":{"result":"已核实的结果"},"check":true}'
~~~

首个 start 仅查询。第二个 start 校验并保存声明、创建实例。act 的 check=true 仅预演，正式封存去掉 check 并加唯一 request_id。将 ID 和视图号换成真实回执中的值，按当前表单填写。成功读标准输出，拒绝读标准错误的 JSON。详见[恢复](recovery.md)。

- 项目声明使用[声明语法](compilation.md#声明)，只需 goal，可选择 rules、records、inputs、finish、intelligence、flow、settings 和 [participation](participation.md)。basis 留给有独立原文的架构包。声明中的 inputs 是字段规格，顶层 inputs 是实参。预演创建加 check=true。trial=true 只建隔离试跑。
- RUN architectures 列出全部来源，RUN architectures project/名称 查当前定义、version 和路径。start {} 在未绑定时展示前八个项目架构。指定 name 取表单，再传 name 和 inputs 复用。传 version 可锁定所见内容。
- 同名且定义一致时直接复用。修改时另取名称，或在核对后把当前 version、完整新 definition 和 name 传给 define，或加本次 inputs 调 start。project.conflict 时先查当前定义。已启动实例沿用快照。创建中断先 read {} 查实例，若只保存了定义可直接复用。
- 项目库保存在 .actrell/v9/architectures/名称.json。project 是保留库名。跨项目使用时显式复制相应 JSON，或取 definition 在目标项目重新启动。程序使用下方架构包路径。

## 架构包试跑与盲测

取得 definitions NAME --behavior ID 的 trial_start 后，把整个对象原样传给 start 取表单。再在同一对象加入 inputs，保留 name、definition_id、trial=true。这样即使项目尚未绑定架构，也能准确试跑指定候选。查看结果用 read，继续试跑用 act。反推者根据实际行为写出自己的理解，再由核对者查阅原文。[试跑与选版](compilation.md)

## 宿主管理

管理命令直接传参数。例如用 `RUN config` 查当前项目绑定，用 `RUN architectures` 列出架构。架构名取回执中的 qualified_name，如 user/editor，斜杠后是架构目录名。

- 项目 .actrell/config.json 可写 {"architecture":"user/名称"}。可绑定 project/名称，或显式指定 builtin/blackboard 体验复杂参考实现。`RUN start --json '{"name":"库名/名称"}'` 获取原文和启动表单。编译及选版见[编译手册](compilation.md)。
- RUN instances 和 RUN trials 提供含版本与来源的清单。外部代码的授权见[作者指南](authoring.md)。
