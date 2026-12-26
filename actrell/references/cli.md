# 运行命令

RUN 是安装目录中的 run。在业务目录执行，或把 --project 目录放在子命令前。三个命令都接收一份完整的 UTF-8 JSON 参数对象，与[原生工具](tools.md)共用字段。

~~~sh
RUN start --json '{}'
RUN start --json - <<'JSON'
{"inputs":{"task":"用户委托"}}
JSON
RUN read --json '{"instance_id":"ID"}'
RUN read --json '{"instance_id":"ID","ref":"action/finish"}'
RUN act --json '{"instance_id":"ID","action":"finish","values":{"result":"已核实的结果"},"check":true}'
~~~

示例假设启动表单要求 task、交付表单要求 result。将 ID 换成实际实例号，按当前表单填写。成功读标准输出，拒绝读标准错误的 JSON。详见[恢复](recovery.md)。

## 宿主管理与位置参数

- 项目 .actrell/config.json 可写 {"architecture":"user/名称"}。省略时自动绑定唯一随包项。RUN architectures 查看可用项，RUN start NAME 获取原文和启动表单。编译及选版见[编译手册](compilation.md)。
- 位置参数调用 RUN start NAME '输入对象'、RUN read ID --ref 引用、RUN act ID 操作名 '值对象' 仍可用。位置参数中的 JSON 只填 inputs 或 values 的内容。每次调用选用一种写法。
- RUN instances 和 RUN trials 提供含版本与来源的清单。RUN config 查看生效配置。外部代码的授权见[作者指南](authoring.md)。
