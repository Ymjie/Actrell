## cli.empty

输入为空。请提供完整 JSON 对象或记忆正文。

## cli.json

JSON 第 {{line}} 行第 {{column}} 列语法错误。

核对引号、逗号和括号。复杂对象用 - 和带引号的 here-document 传入。

## cli.object

请传单个 JSON 对象，字段名使用双引号。

## cli.stdin

一次命令只能有一个参数读取标准输入。

例如 activate NAME '输入JSON' --definition - --version 版本 --check，标准输入只传定义。

## example.architectures

architectures research-brief
首次用原文和启动模板。完整规格用 architectures NAME --ref extraction。

## example.activate

activate research-brief '{"topic":"库存"}'
首次启动用 activate NAME '输入JSON' --version 版本 --definition '定义JSON' --check，成功后去掉 --check。输入契约见 architectures NAME。

## example.compile

compile NAME
带 --definition - --version 版本 --check 从标准输入预演候选。完整契约见 compile NAME。

## example.definitions

definitions NAME --ref 候选编号
用 definitions NAME 列出候选，再用 --diff 比较两个编号。

## example.instances

instances
取得实例编号后用 context ID。

## example.context

context ID --memory M
用 context ID --ref R1 读取成果，--ref contracts/propose/work 展开工作契约。

## example.advance

advance ID
预演加 --check。正式完成看 completed，缺口详见 context ID --ref gaps。

## example.propose

propose ID '{"kind":"校对","objective":"核对数字"}'
直接传提议对象，复杂 JSON 用 propose ID - 读取标准输入。详情见 context ID --ref contracts/propose/work。

## example.claim

claim ID --work W1 --by 编辑
用 context ID --ref contracts/claim 查看全部候选及参与限制。

## example.submit

submit ID CLAIM '{"正文":"校对完成"}'
按领取模板直接填字段。控制用 submit ID CLAIM --control block --reason '等待材料'，恢复用 --control resume。冻结要求见 context ID --ref W1。

## example.memory

memory ID --content '交接说明'
读取用 memory ID M，更新附 --version 版本 --content - 从标准输入读全文。

## example.config

config
查看项目与架构库，架构输入契约见 architectures NAME。
