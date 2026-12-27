# 独立架构重构

- [x] 每个工作项绑定一个架构，状态和事务回执原子提交。
- [x] 用 Python 函数和 Kernel 装饰器定义接口，按用途发现并按需读取参数说明。
- [x] 内置架构把业务逻辑放进自己的包，移除 workflow.py、根级业务 lib 和 architectures/_shared。
- [x] LLM 自行选择协作顺序，移除 guidance.next 和 Codex Stop 阻断。
- [x] 用独立 vote 架构验证自定义初始化、私有状态、Python/CLI 接口和请求重放。
- [x] 用 Codex CLI 和 DeepSeek V4.1 Flash 验证查询接口、投票、计票及关闭。
- [x] 合并架构初始化入口，精简单会话状态，按当前状态筛选接口，验证交接和终验登记依据的回滚、预演和重放。
