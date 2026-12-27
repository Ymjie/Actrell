---
name: actrell-cli
description: 从命令行接入 Actrell。定位 run、指定业务目录、传递 JSON、读取回执或排查 CLI 参数和标准输入时使用。
---

# CLI 接入

从[共用请求表](../../SKILL.md#按意图选请求)取一行的命令和对象。RUN 换成通用 Skill 旁的 run，或 python3 加同目录的 __main__.py。在业务目录可省略 --project 和目录。

~~~sh
RUN --project "<业务目录>" <命令> --json '<完整 JSON 对象>'
~~~

长文本或含单引号时通过标准输入传同一对象。

~~~sh
RUN --project "<业务目录>" <命令> --json - <<'JSON'
<完整 JSON 对象>
JSON
~~~

成功读 stdout，拒绝读 stderr 的 JSON。按[共用回执](../../SKILL.md#按回执推进)继续。切换入口前核对项目、本人凭据目录和上次写入。

管理命令直接传参。RUN config 查绑定，RUN architectures 列库，RUN architectures "<架构名>" 查定义，RUN instances 查正式实例，RUN trials 查试跑。[命令手册](../../references/cli.md) · [架构包管理](../../references/compilation.md)
