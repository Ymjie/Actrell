# CLI 管理接口

前缀 RUN、路径及 JSON 传入方式见[接入说明](SKILL.md#路径与输入)。以下命令直接传位置参数和选项。方括号表示可省，竖线表示择一。名称取 qualified_name，版本取 version。ID 在 definitions 中指 definition_id，修订号取该命令清单的 revision。

生成或编译时查[架构设计](../actrell-design/SKILL.md)。项目 JSON 与外部包共享声明能力，程序可补充动态行为和持久化。

~~~text
RUN config
RUN architectures [--query "<关键词>"]
RUN architectures <名称> [--ref original|extraction]
RUN architectures project/<目标> --replace project/<候选> --version <目标所见版本>
RUN instances
RUN trials [--remove <试跑号>]
RUN trust [<名称> --version <版本> [--revoke]]
RUN compile <名称>
RUN compile <名称> --version <版本> --definition - [--checklist JSON] [--check] [--model <模型>]
RUN definitions <名称>
RUN definitions <名称> --ref <ID>
RUN definitions <名称> --diff <旧ID> <新ID>
RUN definitions <名称> --behavior <ID>
RUN definitions <名称> --reconstruct <ID>
RUN definitions <名称> --review <ID> --report -
RUN definitions <名称> --select <ID> --expected-revision <修订号>
RUN definitions <名称> --export <ID> --output "<目录>" [--overwrite <旧ID>]
RUN maintain <实例号> [<维护操作> --values - [--request-id <请求号>] [--expected-revision <实例修订号>] [--check]]
RUN mcp [--instance <实例号>]
~~~

- config 查项目、个人目录、后端与绑定。architectures 无名称列库，有名称查详情，extraction 仅用于包。instances 查正式实例。trials 查试跑，--remove 删除指定试跑及私有数据。
- --replace 从独立候选文件替换现有目标，二者均填项目全名，目标版本过期时重新比较。--reconstruct 取[独立反推材料](../actrell-compile/SKILL.md#双向核对)。
- trust 无参查授权，变更按已核对的内容版本执行。--checklist 提供审核底稿。definitions --ref 返回 reviews 历史，--export 同时写出定义、审核及可选指引。compile 和 definitions 用于[架构包生命周期](../actrell-compile/SKILL.md)。
- maintain 先按实例号查维护表单，写入遵循[程序维护契约](../actrell-develop/SKILL.md#事务与恢复)。mcp 启动常驻 stdio 服务。
