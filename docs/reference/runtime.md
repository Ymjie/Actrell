# Python 运行时

用 Runtime(project_root) 指定项目。每个运行时有独立的注册表。用 register(module) 加载已导入的 Python 模块，再用 architectures() 查看名称和简介，describe(name) 读取初始化参数和接口概览。

activate(name, params) 创建实例并返回句柄。instances() 列出实例标识、架构和修订。open(instance_id) 在当前注册表中查找实例绑定的架构并校验版本。自定义架构在每个新运行时注册一次。

实例句柄每次读取最新快照。state 返回完整状态的副本。context() 返回摘要、说明和当前接口分组，describe() 列出当前可用动作，describe(name) 查询单个动作。execute(name, params) 返回 instance_id、revision 和 result。

## 事务

写操作按实例串行执行。执行选项由 options=ExecutionOptions(...) 传递。

- expected_revision 指定调用依据的修订号。并发修改引起 RevisionConflict 时，重新读取最新状态。
- request_id 在实例内唯一。同一请求按动作和补齐默认值后的参数重放，返回首次提交的修订、结果及 reused。动作或参数冲突会触发 RequestConflict。
- check=True 在独立快照上预演写操作，返回当前修订、预计结果和 changed，丢弃状态及回执。

每个实例使用 .trellis/instances/<id>/instance.json 及独立的 instance.lock。首次修订为 1。状态发生变化才递增修订号。回执和状态写入同一临时文件，在同步后原子替换，再同步目录。
