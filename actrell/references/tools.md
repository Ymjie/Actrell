# 原生工具与 Python

在包含 actrell 目录的环境里使用 Python 3.10+。通过 list_tools 注册工具，call_tool 的 project 由宿主绑定。失败返回 accepted=false。Runtime 提供同名方法，业务拒绝抛出 KernelError。

~~~python
from actrell.tools import call_tool, list_tools
assert len(list_tools()) == 3
info = call_tool("actrell_read", {})
assert "instances" in info
~~~

| 工具 | 参数 |
| --- | --- |
| actrell_start | {} 获取启动表单，传 inputs 创建，可带 check。管理时可指定 name、version、definition、definition_id、model、trial |
| actrell_read | instance_id，可带 ref、since、offset、limit |
| actrell_act | instance_id、action、values，可带 request_id、expected_revision、check |

工具直接传对象。下例适用于回执提供 record 时。

~~~json
{"instance_id":"实例号","action":"record","values":{"name":"进度","value":2}}
~~~

本地 stdio MCP 使用单独的 Python 3.11+ 环境安装 mcp==2.4.1。以下示例从业务项目目录运行。

~~~sh
uv venv --python 3.12 ~/.local/share/actrell-mcp
uv pip install --python ~/.local/share/actrell-mcp/bin/python 'mcp==2.4.1'
codex mcp add actrell -- ~/.local/share/actrell-mcp/bin/python -B ~/.agents/skills/actrell/__main__.py --project "$PWD" mcp
~~~

服务固定到注册时的项目，使用与 CLI 相同的 ACTRELL_HOME 和架构依赖。每次读取 structuredContent 或等价文本其中一份。参见[命令](cli.md)和[接续](recovery.md)。
