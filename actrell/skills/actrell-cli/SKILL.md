---
name: actrell-cli
description: 从命令行接入 Actrell。定位 run、指定项目、传递 JSON、读取回执、执行架构包管理与维护命令时使用。
---

# CLI 接入

## 路径与输入

RUN 代指本文件目录下 ../../run 的绝对路径，或 python3 加 ../../__main__.py 的绝对路径。项目根目录执行可省 --project 和目录，异地放在子命令前。先按[协议](../actrell-protocol/SKILL.md#按意图选请求)选命令和对象，二选一传入。

~~~sh
RUN --project "<项目目录>" <命令> --json '<完整对象>'
RUN --project "<项目目录>" <命令> --json - <<'JSON'
<完整对象>
JSON
~~~

含单引号或多行用第二种。--json、--definition、--report、--values 各接收 JSON 对象或 `-` 读标准输入。已有文件用 `- < "<文件路径>"`。一次进程调用处理一个请求。身份由请求显式选择。

管理命令直接传参。用 RUN config 核对项目和绑定，RUN architectures 列库，加名称查详情。包、授权、试跑、维护和服务命令查[管理接口](commands.md)。

## 返回

退出码 0 从 stdout 读 JSON。1 从 stderr 读业务或运行错误，2 按 usage 修正命令行。按[提交结果](../actrell-protocol/SKILL.md#异常分支)判断能否重试。[项目配置](../../references/cli.md#宿主管理)
