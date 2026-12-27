# 运行命令

RUN 代表 python3 /安装目录/actrell/__main__.py，在 POSIX Shell 中也可以直接执行 /安装目录/actrell/run。在业务目录执行，或把 --project 目录放在子命令前。define、start、read、act 都接收一份完整的 UTF-8 JSON 参数对象，与[原生工具](tools.md)共用字段。

按[共用请求表](../skills/actrell-protocol/SKILL.md#按意图选请求)选命令与对象。成功读标准输出，拒绝读标准错误的 JSON。跨入口接续时沿用项目、实例号、本人凭据目录和最新视图。[接续与恢复](recovery.md)

## 点名已做好的架构

仅传 name 给 start 查询表单，加 inputs 新建实例。完整名称优先于项目配置，短名跨库重名时按 architecture.ambiguous 的 choices 核对。read 按 name 筛选正式实例。已移走的架构用完整名称查实例快照。

## 项目架构

define 保存完整声明，返回定义编号、版本、启动表单和流程诊断。只检查加 check=true。已保存时按名启动，实参齐全也可一次 start 提交定义与实参。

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
