# 定义架构

[单文件计数器](../../tests/counter.py) 是一个可直接注册的 Python 模块。模块以 name、version、description 描述架构，initial_state 声明初始化参数并返回 JSON 状态。使用 @action 标记普通函数，首个参数接收这次调用的状态草稿。返回值是此次操作的业务结果。

可选的 context(state) 提供精简摘要，validate(state) 检查状态，instructions 提供文本说明。只读操作、校验和可用性条件都应保持输入状态完整。
