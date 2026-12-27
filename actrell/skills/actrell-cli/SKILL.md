---
name: actrell-cli
description: 从命令行接入 Actrell。定位 run、指定项目、传递 JSON、读取回执、执行架构包管理与维护命令时使用。
---

# CLI 接入

## 路径与输入

包目录含 run、__main__.py、SKILL.md 和 references/。所有命令共用 RUN 前缀，先按工作目录替换。

- 在业务目录内用 `"<包目录>/run"`。
- 在其他目录用 `"<包目录>/run" --project "<业务目录>"`。
- 需要指定解释器时将可执行文件替换为 `python3 "<包目录>/__main__.py"`。

宿主指定独立参与者时在 RUN 末尾固定加 --profile "<配置名>"，默认 default。--project 和 --profile 均在子命令前。按[协议](../actrell-protocol/SKILL.md#按意图选请求)取命令和对象。

生成、修订或编译架构时查[架构设计](../actrell-design/SKILL.md)，也可用 `RUN read --json '{"ref":"authoring"}'` 获取能力索引。

~~~sh
RUN <命令> --json '<完整对象>'
RUN <命令> --json - <<'JSON'
<完整对象>
JSON
~~~

含单引号或多行用第二种。--json、--definition、--checklist、--report、--values 各接收 JSON 对象或 `-` 读标准输入。已有文件用 `- < "<文件路径>"`。每次仅一个选项用标准输入。每次显式传递本人视图。

管理命令直接传参。`RUN config` 查绑定，`RUN architectures` 列库，加名称查详情。包、授权、试跑、维护和服务命令查[管理接口](commands.md)。

## 返回

退出码 0 从 stdout 读 JSON。1 从 stderr 读业务或运行错误，2 按 usage 修正命令行。按[提交结果](../actrell-protocol/SKILL.md#异常分支)判断能否重试。[项目配置](../../references/cli.md#宿主管理)
