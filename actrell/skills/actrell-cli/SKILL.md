---
name: actrell-cli
description: 从命令行接入 Actrell。定位 run、指定业务目录、传递 JSON、读取回执或排查 CLI 参数和标准输入时使用。
---

# CLI 接入

从[协议](../actrell-protocol/SKILL.md)取命令和对象。相对此文件定位 ../../run 或 python3 ../../__main__.py，绝对路径代入 RUN。项目内可省 --project 和目录。

~~~sh
RUN --project "<业务目录>" <命令> --json '<完整 JSON 对象>'
~~~

长文本或含单引号时通过标准输入传同一对象。

~~~sh
RUN --project "<业务目录>" <命令> --json - <<'JSON'
<完整 JSON 对象>
JSON
~~~

成功读 stdout，拒绝读 stderr 的 JSON。

管理命令直接传参。RUN config 查绑定，RUN architectures 列库，加架构名查详情。[命令手册](../../references/cli.md) · [架构包管理](../../references/compilation.md)
