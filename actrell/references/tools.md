# 原生工具与 Python

CLI、Python 和本地 stdio MCP 共用 read、start、act。按[运行 Skill](../SKILL.md#选择入口)选择入口。CLI 和 Python 接口使用 Python 3.10+ 标准库，外部架构的额外依赖按其声明安装。宿主先写文件，三个入口共用[项目架构](cli.md#项目架构)。外部包编译、授权和选版通过 CLI 或 Python 的 Runtime 办理。

生成或修订架构时查[架构设计](../skills/actrell-design/SKILL.md)。Python 用 `Runtime(project).read(ref="authoring")`，MCP 用 `actrell_read {"ref":"authoring"}`。两者都返回正文 detail 和项目架构目录 directory。

## 嵌入 Python

把 actrell 的父目录加入宿主的 Python 模块搜索路径。通过 list_tools 注册工具，宿主给 call_tool 绑定业务项目根目录。下面从业务目录运行。失败返回 accepted=false。Runtime 提供同名方法，业务拒绝抛出 KernelError，用 actrell.failure(error) 取得同形回执。工具清单在连接内固定，帮助按[指引引用](guidance.md)追加读取。

~~~python
from actrell.tools import call_tool, list_tools
assert len(list_tools()) == 3
info = call_tool("actrell_read", {}, project=".")
assert "instances" in info
~~~

[共用请求表](../skills/actrell-protocol/SKILL.md#按意图选请求)列出参数和回执规则。按需查阅 [MCP 接入](../skills/actrell-mcp/SKILL.md)、[CLI 接入](../skills/actrell-cli/SKILL.md)或[署名协作](participation.md)。

## 选装本地 MCP

Actrell 随包提供服务入口。由部署者手动安装 SDK 2.x 并在宿主注册。先在独立环境中安装和核对，Python 版本按 SDK 要求选择。下面以 Python 3.12 为例。

~~~sh
python3.12 -m venv "$HOME/.local/share/actrell-mcp"
MCP_PY="$HOME/.local/share/actrell-mcp/bin/python"
"$MCP_PY" -m pip install 'mcp>=2,<3'
"$MCP_PY" -c 'import sys, importlib.metadata as m; from mcp import stdio_server; print(sys.executable, m.version("mcp"))'
~~~

在宿主的 stdio 服务列表中添加以下条目，外层配置格式按宿主要求填写。将路径换成实际绝对路径，每个参数单列。command 指向已安装 SDK 的解释器，Windows 虚拟环境使用 Scripts 下的 python.exe。个人目录、架构依赖和项目与 CLI 保持一致。

~~~json
{
  "command": "/home/user/.local/share/actrell-mcp/bin/python",
  "args": ["-B", "/home/user/tools/actrell/__main__.py", "--project", "/home/user/work/report", "mcp"],
  "env": {"ACTRELL_HOME": "/home/user/.actrell"}
}
~~~

### 可选的宿主注册示例

在业务项目根目录执行，沿用上面的 MCP_PY。按安装位置设置 ENTRY。每条注册命令将服务固定到当时的项目，换项目时核对服务名和绑定目录。

~~~sh
ENTRY="$HOME/tools/actrell/__main__.py"
export ACTRELL_HOME="${ACTRELL_HOME:-$HOME/.actrell}"
~~~

Codex CLI

~~~sh
codex mcp add actrell --env "ACTRELL_HOME=$ACTRELL_HOME" -- "$MCP_PY" -B "$ENTRY" --project "$PWD" mcp
~~~

Claude Code

~~~sh
claude mcp add --scope local actrell --env "ACTRELL_HOME=$ACTRELL_HOME" -- "$MCP_PY" -B "$ENTRY" --project "$PWD" mcp
~~~

### 验证与修复

1. 让宿主重连，查看工具列表中的三个通用入口和描述里的固定项目。确认目录后调用 actrell_read 传 {}，检查 instances 和 trials。每次读取 structuredContent 或等价文本其中一份。
2. 若启动失败，检查宿主的服务日志或用相同命令和环境手动启动。正常服务等待标准输入。诊断写到标准错误。遇到 mcp.sdk_unavailable 时核对 python、requirement 和 message，按上面的步骤修复独立环境，更新 command 后重连。路径错误时先核对项目目录、解释器和入口文件。
3. SDK 暂时装不上时，按[入口选择](../SKILL.md#选择入口)用 CLI 或 Python [接续](recovery.md)。仅能调用 MCP 时，把具体启动诊断和配置交给部署者修复。需要切换解释器时一并配置架构依赖。

## 视图与流程工具

Python 用 Runtime(project, profile="<名称>") 创建入口，call_tool 由宿主传同名关键字。CLI 和 MCP 在子命令前指定 --profile，省略时使用 default。普通办理使用同一套参数。

~~~python
from pathlib import Path
from tempfile import TemporaryDirectory
from actrell import Runtime
with TemporaryDirectory() as project:
    api = Runtime(project)
    path = Path(api.read(ref="authoring")["directory"]) / "记录.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"goal":"记录检查结果"}', encoding="utf-8")
    view = api.start("记录", {})
    step = api.act(view["view_id"], "record", {"name":"实测", "value":12})
    assert api.read(view_id=step["view_id"], ref="record/实测")["detail"]["value"] == 12
    assert api.act(step["view_id"], "finish", {"result":12})["completed"]
~~~

智能行为按所见视图及所选材料的局部版本验证。即使同时操作一个实例，每位参与者也应携带自己的视图。

stdio MCP 同样需要调用者显式提交自己的视图。finish 需要当前修订中包含 finish 的视图。默认工具始终是三个通用入口。在上述服务参数末尾追加 --instance ID 可为一个已创建的声明式流程额外提供静态业务工具。跨阶段同名且字段相同的操作共用工具，字段变化的操作走通用入口。先读取实例，按当前可用操作办理。静态业务工具在 values 内填写字段，外层必填 view_id，可选 check、expected_revision、full。实例号及操作名已由工具绑定。
